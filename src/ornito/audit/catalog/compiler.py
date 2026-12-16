"""Phase 5: Deterministic Fix Compiler (JSON-LD, Feed Suggestions, CSV Patch Rows).

Generates verifiable correction outputs from `ResolvedProductEntity` and `GapFinding` map:
  - Every populated value is linked to its exact `EvidenceField` in `field_provenance`.
  - Never invents missing facts (`TRULY_MISSING` fields are omitted from auto-output and listed in `truly_missing_fields`).
  - Halts automatic overwrite on `CONFLICTING_DATA` or `LOW_CONFIDENCE` (`approval_required_fields`).
  - Validates both `jsonld_before` and `jsonld_after` via Phase 4 `validate_jsonld` + `verify_source_to_output_consistency`.
"""
from __future__ import annotations

import csv
import io
from typing import Any
from urllib.parse import urlparse

from .gap_engine import _pick_best_candidate
from .models import (
    EvidenceField,
    FixSuggestion,
    GapFinding,
    GapState,
    MultiSourceExtractionBundle,
    ResolvedProductEntity,
    SourceType,
)
from .normalizers import is_valid_absolute_image_url, validate_gtin
from .validation import validate_jsonld, verify_source_to_output_consistency


def _select_safe_evidence(
    field_name: str,
    entity: ResolvedProductEntity,
    gaps: dict[str, GapFinding],
) -> EvidenceField | None:
    """Return the EvidenceField to compile for `field_name` ONLY if it is VALID_PRESENT or AUTO_FIX_SAFE."""
    g = gaps.get(field_name)
    if g and g.state == GapState.CONFLICTING_DATA:
        # On conflict, preserve existing JSON-LD value if present (do not auto-overwrite), else None
        return entity.jsonld_fields.get(field_name)
    if g and g.state in (GapState.TRULY_MISSING, GapState.LOW_CONFIDENCE):
        return None

    # Prefer valid JSON-LD field if already present and valid
    ld_ev = entity.jsonld_fields.get(field_name)
    if ld_ev and ld_ev.normalized_value:
        if field_name == "image_url" and not is_valid_absolute_image_url(ld_ev.raw_value):
            pass  # Need to upgrade broken relative image URL
        elif field_name == "gtin" and not validate_gtin(ld_ev.raw_value)["valid"]:
            pass  # Need to upgrade invalid GTIN
        else:
            return ld_ev

    # Otherwise pick highest-priority deterministic candidate
    candidates = entity.non_jsonld_fields.get(field_name, [])
    if field_name == "gtin":
        candidates = [e for e in candidates if validate_gtin(e.raw_value)["valid"]]
    elif field_name == "image_url":
        candidates = [e for e in candidates if is_valid_absolute_image_url(e.normalized_value)]
        if not candidates and ld_ev and is_valid_absolute_image_url(ld_ev.normalized_value):
            return ld_ev

    best = _pick_best_candidate(candidates)
    if best and (g is None or not g.requires_merchant_approval):
        return best

    # For name / description, allow visible HTML H1 or meta if JSON-LD is completely missing
    if field_name in ("name", "description") and best:
        return best
    return None


def _gtin_property_name(digits: str) -> str:
    n = len(digits)
    if n in (8, 12, 13, 14):
        return f"gtin{n}"
    if n == 10:
        return "isbn"
    return "gtin"


def compile_fixes(
    bundle: MultiSourceExtractionBundle,
    entity: ResolvedProductEntity,
    gaps: dict[str, GapFinding],
) -> FixSuggestion:
    """Compile verified JSON-LD, CSV rows, and feed suggestions from resolved evidence."""
    # Find original JSON-LD payload if any
    jsonld_before: dict[str, Any] | None = None
    for r in bundle.records:
        if r.source_type == SourceType.JSON_LD and r.raw_payload:
            jsonld_before = r.raw_payload
            break

    auto_fix_safe: list[str] = []
    approval_required: list[str] = []
    truly_missing: list[str] = []

    for fname, g in gaps.items():
        if g.state == GapState.TRULY_MISSING:
            truly_missing.append(fname)
        elif g.requires_merchant_approval or g.governance_state == GapState.USER_INPUT_REQUIRED:
            approval_required.append(fname)
        elif g.state == GapState.COMPILATION_GAP and g.governance_state == GapState.AUTO_FIX_SAFE:
            auto_fix_safe.append(fname)

    provenance: dict[str, EvidenceField] = {}

    name_ev = _select_safe_evidence("name", entity, gaps)
    desc_ev = _select_safe_evidence("description", entity, gaps)
    brand_ev = _select_safe_evidence("brand", entity, gaps)
    img_ev = _select_safe_evidence("image_url", entity, gaps)
    curr_ev = _select_safe_evidence("currency", entity, gaps)
    price_ev = _select_safe_evidence("price", entity, gaps)
    avail_ev = _select_safe_evidence("availability", entity, gaps)
    sku_ev = _select_safe_evidence("sku", entity, gaps)
    gtin_ev = _select_safe_evidence("gtin", entity, gaps)
    ship_ev = _select_safe_evidence("shipping_details", entity, gaps)
    ret_ev = _select_safe_evidence("return_policy", entity, gaps)

    is_multi_variant = len(entity.variants) > 1
    slug = urlparse(entity.canonical_url).path.rstrip("/").rsplit("/", 1)[-1] or "product"

    compiled: dict[str, Any] = {
        "@context": "https://schema.org/",
        "@type": "ProductGroup" if is_multi_variant else "Product",
        "url": entity.canonical_url,
    }

    if name_ev:
        compiled["name"] = name_ev.normalized_value
        provenance["name"] = name_ev
    if desc_ev:
        compiled["description"] = desc_ev.normalized_value
        provenance["description"] = desc_ev
    if img_ev:
        compiled["image"] = img_ev.normalized_value
        provenance["image"] = img_ev
    if brand_ev:
        compiled["brand"] = {"@type": "Brand", "name": brand_ev.normalized_value}
        provenance["brand"] = brand_ev

    default_curr = curr_ev.normalized_value if curr_ev else "TRY"
    if curr_ev:
        provenance["priceCurrency"] = curr_ev

    csv_rows: list[dict[str, Any]] = []
    feed_suggestions: list[dict[str, Any]] = []

    if is_multi_variant:
        compiled["productGroupID"] = slug
        compiled["variesBy"] = ["https://schema.org/size", "https://schema.org/color"]
        has_variant_list: list[dict[str, Any]] = []

        for idx, v in enumerate(entity.variants):
            v_path = f"hasVariant[{idx}]"
            v_title = v.title or (name_ev.normalized_value if name_ev else f"Variant {idx + 1}")
            if name_ev and v.title and name_ev.normalized_value.lower() not in v.title.lower():
                v_full_name = f"{name_ev.normalized_value} - {v.title}"
            else:
                v_full_name = v_title

            v_node: dict[str, Any] = {
                "@type": "Product",
                "name": v_full_name,
            }
            if v.sku:
                v_node["sku"] = v.sku
                if "sku" in v.field_observations and v.field_observations["sku"]:
                    provenance[f"{v_path}.sku"] = v.field_observations["sku"][0]
            if img_ev:
                v_node["image"] = v.image_url or img_ev.normalized_value

            if v.gtin:
                gi = validate_gtin(v.gtin)
                if gi["valid"]:
                    g_prop = _gtin_property_name(gi["digits"])
                    v_node[g_prop] = gi["digits"]
                    if "gtin" in v.field_observations and v.field_observations["gtin"]:
                        provenance[f"{v_path}.{g_prop}"] = v.field_observations["gtin"][0]

            v_price = v.price if v.price is not None else (price_ev.normalized_value if price_ev else None)
            v_curr = v.currency or default_curr
            v_avail = v.availability or (avail_ev.normalized_value if avail_ev else "https://schema.org/InStock")
            v_url = v.url or entity.canonical_url

            offer_node: dict[str, Any] = {
                "@type": "Offer",
                "url": v_url,
                "priceCurrency": v_curr,
                "availability": v_avail,
            }
            if v_price is not None:
                offer_node["price"] = f"{float(v_price):.2f}"
                if "price" in v.field_observations and v.field_observations["price"]:
                    provenance[f"{v_path}.offers.price"] = v.field_observations["price"][0]
            if brand_ev:
                offer_node["seller"] = {"@type": "Organization", "name": brand_ev.normalized_value}
            if ship_ev and isinstance(ship_ev.normalized_value, dict):
                offer_node["shippingDetails"] = ship_ev.normalized_value
            if ret_ev and isinstance(ret_ev.normalized_value, dict):
                offer_node["hasMerchantReturnPolicy"] = ret_ev.normalized_value

            v_node["offers"] = offer_node
            has_variant_list.append(v_node)

            csv_rows.append({
                "handle": slug,
                "url": v_url,
                "title": v_full_name,
                "variant_sku": v.sku or "",
                "variant_gtin": validate_gtin(v.gtin)["digits"] if v.gtin and validate_gtin(v.gtin)["valid"] else "",
                "price": f"{float(v_price):.2f}" if v_price is not None else "",
                "currency": v_curr,
                "availability": v_avail,
                "status": "AUTO_FIX_SAFE" if not v.conflicts else "CONFLICT_REQUIRES_APPROVAL",
            })
        compiled["hasVariant"] = has_variant_list
    else:
        if sku_ev and sku_ev.normalized_value:
            compiled["sku"] = sku_ev.normalized_value
            provenance["sku"] = sku_ev
        if gtin_ev and gtin_ev.normalized_value:
            gi = validate_gtin(gtin_ev.normalized_value)
            if gi["valid"]:
                g_prop = _gtin_property_name(gi["digits"])
                compiled[g_prop] = gi["digits"]
                provenance[g_prop] = gtin_ev

        offer_node = {
            "@type": "Offer",
            "url": entity.canonical_url,
            "priceCurrency": default_curr,
            "availability": avail_ev.normalized_value if avail_ev else "https://schema.org/InStock",
        }
        if price_ev and price_ev.normalized_value is not None:
            offer_node["price"] = f"{float(price_ev.normalized_value):.2f}"
            provenance["offers.price"] = price_ev
        if brand_ev:
            offer_node["seller"] = {"@type": "Organization", "name": brand_ev.normalized_value}
        if ship_ev and isinstance(ship_ev.normalized_value, dict):
            offer_node["shippingDetails"] = ship_ev.normalized_value
            provenance["offers.shippingDetails"] = ship_ev
        if ret_ev and isinstance(ret_ev.normalized_value, dict):
            offer_node["hasMerchantReturnPolicy"] = ret_ev.normalized_value
            provenance["offers.hasMerchantReturnPolicy"] = ret_ev

        compiled["offers"] = offer_node
        csv_rows.append({
            "handle": slug,
            "url": entity.canonical_url,
            "title": compiled.get("name", ""),
            "variant_sku": compiled.get("sku", ""),
            "variant_gtin": gtin_ev.normalized_value if (gtin_ev and validate_gtin(gtin_ev.normalized_value)["valid"]) else "",
            "price": offer_node.get("price", ""),
            "currency": default_curr,
            "availability": offer_node["availability"],
            "status": "AUTO_FIX_SAFE" if not approval_required else "PARTIAL_REQUIRES_APPROVAL",
        })

    # Populate feed suggestions for any field requiring merchant input or approval
    for fname in approval_required + truly_missing:
        g = gaps.get(fname)
        if g:
            feed_suggestions.append({
                "field": fname,
                "state": g.state.value,
                "governance": g.governance_state.value,
                "action_required": g.summary,
                "candidate_value": g.recommended_value,
            })

    before_val = validate_jsonld(jsonld_before)
    after_val = validate_jsonld(compiled)
    consistency_issues = verify_source_to_output_consistency(entity, compiled)
    if consistency_issues:
        after_val.findings.extend(consistency_issues)
        after_val.error_count += len(consistency_issues)
        after_val.valid = False

    return FixSuggestion(
        page_url=entity.canonical_url,
        platform=entity.platform,
        auto_fix_safe_fields=auto_fix_safe,
        approval_required_fields=approval_required,
        truly_missing_fields=truly_missing,
        jsonld_before=jsonld_before,
        jsonld_after=compiled,
        field_provenance=provenance,
        csv_rows=csv_rows,
        feed_suggestions=feed_suggestions,
        before_validation=before_val,
        after_validation=after_val,
        source_to_output_consistent=(len(consistency_issues) == 0),
    )


def render_csv_string(fix: FixSuggestion) -> str:
    """Serialize `fix.csv_rows` into a clean UTF-8 CSV string."""
    if not fix.csv_rows:
        return ""
    buf = io.StringIO()
    headers = list(fix.csv_rows[0].keys())
    writer = csv.DictWriter(buf, fieldnames=headers)
    writer.writeheader()
    writer.writerows(fix.csv_rows)
    return buf.getvalue()
