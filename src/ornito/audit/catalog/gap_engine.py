"""Phase 3: Deterministic Compilation Gap Engine.

Evaluates a `ResolvedProductEntity` and classifies every critical merchant/product field
and variant structure into explicit states:
  - `COMPILATION_GAP`: Observable in HTML / Microdata / Embedded JS / API, but missing or broken in JSON-LD.
  - `TRULY_MISSING`: Not present in any source layer (merchant must supply it; never hallucinated).
  - `CONFLICTING_DATA`: Present across layers (e.g. HTML vs JSON-LD price) with conflicting values.
  - `LOW_CONFIDENCE`: Extracted only from unstructured/free text regex or with invalid check digit.
  - `AUTO_FIX_SAFE`: Governance state when a `COMPILATION_GAP` has deterministic, validated, non-conflicting evidence.
  - `USER_INPUT_REQUIRED`: Governance state when `TRULY_MISSING`, `CONFLICTING_DATA`, or `LOW_CONFIDENCE`.
"""
from __future__ import annotations

from typing import Any

from .models import (
    EvidenceField,
    GapFinding,
    GapState,
    MatchConfidence,
    ResolvedProductEntity,
    SourceType,
)
from .normalizers import is_valid_absolute_image_url, validate_gtin

DETERMINISTIC_SOURCES = {
    SourceType.SHOPIFY_API,
    SourceType.WOOCOMMERCE_API,
    SourceType.EMBEDDED_JS,
    SourceType.MICRODATA,
    SourceType.OPENGRAPH,
}

# Source priority when picking the best candidate value for a compilation gap
SOURCE_PRIORITY = {
    SourceType.SHOPIFY_API: 1,
    SourceType.WOOCOMMERCE_API: 2,
    SourceType.EMBEDDED_JS: 3,
    SourceType.MICRODATA: 4,
    SourceType.OPENGRAPH: 5,
    SourceType.VISIBLE_HTML: 6,
}


def _pick_best_candidate(candidates: list[EvidenceField]) -> EvidenceField | None:
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda e: (SOURCE_PRIORITY.get(e.source_type, 99), -e.confidence),
    )[0]


def _distinct_normalized_values(obs_list: list[EvidenceField], *, numeric: bool = False) -> set[Any]:
    vals = set()
    for e in obs_list:
        v = e.normalized_value
        if v is None or v == "":
            continue
        if numeric:
            try:
                vals.add(round(float(v), 2))
            except Exception:
                vals.add(str(v).strip().lower())
        elif isinstance(v, (dict, list)):
            continue
        else:
            vals.add(str(v).strip().lower())
    return vals


def analyze_compilation_gaps(entity: ResolvedProductEntity) -> dict[str, GapFinding]:
    """Run deterministic Compilation Gap classification on `entity`."""
    findings: dict[str, GapFinding] = {}

    # 1. Product Schema Presence (`product_schema`)
    has_jsonld = bool(entity.jsonld_fields) or entity.jsonld_variant_count > 0
    has_other_product = bool(entity.non_jsonld_fields) or entity.total_discovered_variant_count > 0
    if not has_jsonld:
        all_candidates = [ev for evs in entity.non_jsonld_fields.values() for ev in evs]
        if has_other_product:
            best = _pick_best_candidate(all_candidates)
            safe = bool(best and best.source_type in DETERMINISTIC_SOURCES and entity.match_confidence != MatchConfidence.AMBIGUOUS)
            findings["product_schema"] = GapFinding(
                field_name="product_schema",
                state=GapState.COMPILATION_GAP,
                governance_state=GapState.AUTO_FIX_SAFE if safe else GapState.USER_INPUT_REQUIRED,
                confidence=best.confidence if best else 0.85,
                summary="Product data exists in page/backend layers (Microdata, JS, or API) but @type=Product/ProductGroup JSON-LD is missing.",
                candidate_evidence=all_candidates[:5],
                recommended_value="Compile Product/ProductGroup JSON-LD",
                requires_merchant_approval=not safe,
            )
        else:
            findings["product_schema"] = GapFinding(
                field_name="product_schema",
                state=GapState.TRULY_MISSING,
                governance_state=GapState.USER_INPUT_REQUIRED,
                confidence=1.0,
                summary="No Product JSON-LD or extractable product data found on page.",
                requires_merchant_approval=True,
            )

    # 2. Variants (`variants`)
    if entity.total_discovered_variant_count > 1 and entity.jsonld_variant_count < entity.total_discovered_variant_count:
        missing_count = entity.total_discovered_variant_count - entity.jsonld_variant_count
        findings["variants"] = GapFinding(
            field_name="variants",
            state=GapState.COMPILATION_GAP,
            governance_state=GapState.AUTO_FIX_SAFE,
            confidence=0.98,
            summary=(
                f"Page/backend exposes {entity.total_discovered_variant_count} product variants, "
                f"but JSON-LD only exposes {entity.jsonld_variant_count} ({missing_count} variants uncompiled)."
            ),
            recommended_value=entity.total_discovered_variant_count,
            requires_merchant_approval=False,
        )

    # 3. Price (`price`) — Check conflicts first!
    ld_price = entity.jsonld_fields.get("price")
    other_prices = entity.non_jsonld_fields.get("price", [])
    all_prices = ([ld_price] if ld_price else []) + other_prices
    distinct_prices = _distinct_normalized_values(all_prices, numeric=True)

    # Also check if single-variant JSON-LD price conflicts with primary HTML/JS price when there's only 1 variant
    # (If a multi-variant product has different variant prices, check variant-level conflicts instead)
    has_variant_price_conflict = any("price" in v.conflicts for v in entity.variants)
    is_single_price_conflict = len(distinct_prices) > 1 and entity.total_discovered_variant_count <= 1

    if has_variant_price_conflict or is_single_price_conflict:
        findings["price"] = GapFinding(
            field_name="price",
            state=GapState.CONFLICTING_DATA,
            governance_state=GapState.USER_INPUT_REQUIRED,
            confidence=1.0,
            summary=f"Conflicting prices detected across sources: {sorted(distinct_prices)}. Auto-fix halted.",
            structured_evidence=ld_price,
            candidate_evidence=other_prices,
            recommended_value=None,
            requires_merchant_approval=True,
        )
    elif ld_price is None:
        best_p = _pick_best_candidate(other_prices)
        if best_p:
            safe = best_p.source_type in DETERMINISTIC_SOURCES and best_p.confidence >= 0.9
            findings["price"] = GapFinding(
                field_name="price",
                state=GapState.COMPILATION_GAP if safe else GapState.LOW_CONFIDENCE,
                governance_state=GapState.AUTO_FIX_SAFE if safe else GapState.USER_INPUT_REQUIRED,
                confidence=best_p.confidence,
                summary=f"Price ({best_p.normalized_value}) found in {best_p.source_type.value} but missing from JSON-LD.",
                candidate_evidence=other_prices,
                recommended_value=best_p.normalized_value,
                requires_merchant_approval=not safe,
            )
        else:
            findings["price"] = GapFinding(
                field_name="price",
                state=GapState.TRULY_MISSING,
                governance_state=GapState.USER_INPUT_REQUIRED,
                confidence=1.0,
                summary="Price is missing from JSON-LD and could not be observed in any page source.",
                requires_merchant_approval=True,
            )
    else:
        findings["price"] = GapFinding(
            field_name="price",
            state=GapState.VALID_PRESENT,
            governance_state=GapState.VALID_PRESENT,
            confidence=1.0,
            summary="Price is present and consistent in JSON-LD.",
            structured_evidence=ld_price,
            recommended_value=ld_price.normalized_value,
            requires_merchant_approval=False,
        )

    # 4. GTIN / Barcode (`gtin`) — Check format/check-digit via python-stdnum
    ld_gtin = entity.jsonld_fields.get("gtin")
    other_gtins = entity.non_jsonld_fields.get("gtin", [])
    if ld_gtin:
        g_check = validate_gtin(ld_gtin.raw_value)
        if not g_check["valid"]:
            # Invalid GTIN in JSON-LD! Check if a valid one exists in backend
            valid_candidates = [e for e in other_gtins if validate_gtin(e.raw_value)["valid"]]
            best_g = _pick_best_candidate(valid_candidates)
            findings["gtin"] = GapFinding(
                field_name="gtin",
                state=GapState.COMPILATION_GAP if best_g else GapState.LOW_CONFIDENCE,
                governance_state=GapState.AUTO_FIX_SAFE if best_g else GapState.USER_INPUT_REQUIRED,
                confidence=best_g.confidence if best_g else 0.2,
                summary=f"JSON-LD GTIN '{ld_gtin.raw_value}' failed check-digit validation ({g_check['reason']}).",
                structured_evidence=ld_gtin,
                candidate_evidence=other_gtins,
                recommended_value=best_g.normalized_value if best_g else None,
                requires_merchant_approval=best_g is None,
            )
        else:
            findings["gtin"] = GapFinding(
                field_name="gtin",
                state=GapState.VALID_PRESENT,
                governance_state=GapState.VALID_PRESENT,
                confidence=1.0,
                summary=f"Valid {g_check['format']} ({g_check['digits']}) present in JSON-LD.",
                structured_evidence=ld_gtin,
                recommended_value=g_check["digits"],
                requires_merchant_approval=False,
            )
    else:
        valid_candidates = [e for e in other_gtins if validate_gtin(e.raw_value)["valid"]]
        invalid_candidates = [e for e in other_gtins if not validate_gtin(e.raw_value)["valid"]]
        best_valid = _pick_best_candidate(valid_candidates)
        if best_valid:
            safe = best_valid.source_type in DETERMINISTIC_SOURCES
            findings["gtin"] = GapFinding(
                field_name="gtin",
                state=GapState.COMPILATION_GAP,
                governance_state=GapState.AUTO_FIX_SAFE if safe else GapState.USER_INPUT_REQUIRED,
                confidence=best_valid.confidence,
                summary=f"Valid GTIN ({best_valid.normalized_value}) exists in {best_valid.source_type.value} ({best_valid.source_locator}) but is missing from JSON-LD.",
                candidate_evidence=valid_candidates,
                recommended_value=best_valid.normalized_value,
                requires_merchant_approval=not safe,
            )
        elif invalid_candidates:
            b_inv = invalid_candidates[0]
            findings["gtin"] = GapFinding(
                field_name="gtin",
                state=GapState.LOW_CONFIDENCE,
                governance_state=GapState.USER_INPUT_REQUIRED,
                confidence=0.3,
                summary=f"Candidate barcode '{b_inv.raw_value}' found in {b_inv.source_type.value} failed GTIN check-digit validation; will not auto-compile.",
                candidate_evidence=invalid_candidates,
                recommended_value=None,
                requires_merchant_approval=True,
            )
        else:
            findings["gtin"] = GapFinding(
                field_name="gtin",
                state=GapState.TRULY_MISSING,
                governance_state=GapState.USER_INPUT_REQUIRED,
                confidence=1.0,
                summary="GTIN/barcode is not present in JSON-LD, embedded JS, or backend API. Merchant input required.",
                requires_merchant_approval=True,
            )

    # 5. SKU (`sku`), Brand (`brand`), Currency (`currency`), Availability (`availability`)
    for fname in ("sku", "brand", "currency", "availability"):
        ld_ev = entity.jsonld_fields.get(fname)
        other_evs = entity.non_jsonld_fields.get(fname, [])
        if ld_ev and ld_ev.normalized_value:
            # Check conflict on availability or brand
            distinct_vals = _distinct_normalized_values([ld_ev] + [e for e in other_evs if e.source_type in DETERMINISTIC_SOURCES])
            if fname == "availability" and len(distinct_vals) > 1 and entity.total_discovered_variant_count <= 1:
                findings[fname] = GapFinding(
                    field_name=fname,
                    state=GapState.CONFLICTING_DATA,
                    governance_state=GapState.USER_INPUT_REQUIRED,
                    confidence=1.0,
                    summary=f"Conflicting {fname} across sources: {sorted(distinct_vals)}.",
                    structured_evidence=ld_ev,
                    candidate_evidence=other_evs,
                    requires_merchant_approval=True,
                )
            else:
                findings[fname] = GapFinding(
                    field_name=fname,
                    state=GapState.VALID_PRESENT,
                    governance_state=GapState.VALID_PRESENT,
                    confidence=1.0,
                    summary=f"{fname} is present in JSON-LD.",
                    structured_evidence=ld_ev,
                    recommended_value=ld_ev.normalized_value,
                    requires_merchant_approval=False,
                )
        else:
            best = _pick_best_candidate(other_evs)
            if best and best.normalized_value:
                safe = best.source_type in DETERMINISTIC_SOURCES and best.confidence >= 0.9
                findings[fname] = GapFinding(
                    field_name=fname,
                    state=GapState.COMPILATION_GAP if safe else GapState.LOW_CONFIDENCE,
                    governance_state=GapState.AUTO_FIX_SAFE if safe else GapState.USER_INPUT_REQUIRED,
                    confidence=best.confidence,
                    summary=f"{fname} ('{best.normalized_value}') found in {best.source_type.value} but missing from JSON-LD.",
                    candidate_evidence=other_evs,
                    recommended_value=best.normalized_value,
                    requires_merchant_approval=not safe,
                )
            else:
                findings[fname] = GapFinding(
                    field_name=fname,
                    state=GapState.TRULY_MISSING,
                    governance_state=GapState.USER_INPUT_REQUIRED,
                    confidence=1.0,
                    summary=f"{fname} is missing from all sources.",
                    requires_merchant_approval=True,
                )

    # 6. Image URL (`image_url`) — Detect relative/broken image URLs in JSON-LD vs valid CDN URLs
    ld_img = entity.jsonld_fields.get("image_url")
    other_imgs = entity.non_jsonld_fields.get("image_url", [])
    if ld_img and is_valid_absolute_image_url(ld_img.raw_value):
        findings["image_url"] = GapFinding(
            field_name="image_url",
            state=GapState.VALID_PRESENT,
            governance_state=GapState.VALID_PRESENT,
            confidence=1.0,
            summary="Valid absolute image URL present in JSON-LD.",
            structured_evidence=ld_img,
            recommended_value=ld_img.normalized_value,
            requires_merchant_approval=False,
        )
    else:
        best_img = _pick_best_candidate([e for e in other_imgs if is_valid_absolute_image_url(e.normalized_value)])
        if best_img:
            findings["image_url"] = GapFinding(
                field_name="image_url",
                state=GapState.COMPILATION_GAP,
                governance_state=GapState.AUTO_FIX_SAFE,
                confidence=best_img.confidence,
                summary="JSON-LD image URL is missing or relative/broken, but full CDN image URL exists in page/API.",
                structured_evidence=ld_img,
                candidate_evidence=other_imgs,
                recommended_value=best_img.normalized_value,
                requires_merchant_approval=False,
            )
        elif ld_img and is_valid_absolute_image_url(ld_img.normalized_value):
            findings["image_url"] = GapFinding(
                field_name="image_url",
                state=GapState.COMPILATION_GAP,
                governance_state=GapState.AUTO_FIX_SAFE,
                confidence=0.95,
                summary=f"Relative image URL '{ld_img.raw_value}' resolved to absolute URL '{ld_img.normalized_value}'.",
                structured_evidence=ld_img,
                recommended_value=ld_img.normalized_value,
                requires_merchant_approval=False,
            )
        else:
            findings["image_url"] = GapFinding(
                field_name="image_url",
                state=GapState.TRULY_MISSING,
                governance_state=GapState.USER_INPUT_REQUIRED,
                confidence=1.0,
                summary="No valid absolute product image URL found.",
                requires_merchant_approval=True,
            )

    # 7. Shipping Details (`shipping_details`) & Return Policy (`return_policy`)
    for policy_field, label in (("shipping_details", "OfferShippingDetails"), ("return_policy", "MerchantReturnPolicy")):
        ld_pol = entity.jsonld_fields.get(policy_field)
        other_pols = entity.non_jsonld_fields.get(policy_field, [])
        if ld_pol:
            findings[policy_field] = GapFinding(
                field_name=policy_field,
                state=GapState.VALID_PRESENT,
                governance_state=GapState.VALID_PRESENT,
                confidence=1.0,
                summary=f"{label} is present in JSON-LD.",
                structured_evidence=ld_pol,
                recommended_value=ld_pol.normalized_value,
                requires_merchant_approval=False,
            )
        elif other_pols:
            best_pol = _pick_best_candidate(other_pols)
            # Policy text extracted from visible HTML via regex is a COMPILATION_GAP,
            # but requires merchant confirmation of exact structured rate/window before publishing
            is_structured_pol = best_pol is not None and isinstance(best_pol.normalized_value, dict)
            findings[policy_field] = GapFinding(
                field_name=policy_field,
                state=GapState.COMPILATION_GAP,
                governance_state=GapState.AUTO_FIX_SAFE if is_structured_pol else GapState.USER_INPUT_REQUIRED,
                confidence=best_pol.confidence if best_pol else 0.75,
                summary=f"{label} text observed on page ('{best_pol.raw_snippet if best_pol else ''}'), but missing from JSON-LD.",
                candidate_evidence=other_pols,
                recommended_value=best_pol.normalized_value if best_pol else None,
                requires_merchant_approval=not is_structured_pol,
            )
        else:
            findings[policy_field] = GapFinding(
                field_name=policy_field,
                state=GapState.TRULY_MISSING,
                governance_state=GapState.USER_INPUT_REQUIRED,
                confidence=1.0,
                summary=f"{label} is not present in JSON-LD or visible page text.",
                requires_merchant_approval=True,
            )

    return findings
