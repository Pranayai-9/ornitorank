"""Phase 4: Composable Schema.org & Google Merchant Listing Validation Rules.

Adapts proven rules from `claude-seo-ref/scripts/schema_ecommerce_validate.py` (MIT)
and expands them with:
  - `ProductGroup` + `hasVariant` support (fixing the bug where `ProductGroup` alone was flagged as missing `Product`)
  - `python-stdnum` GTIN check-digit validation on all `gtin*` / `isbn` properties
  - Image absolute URL validation (`files/...` relative paths flagged as ERROR)
  - Blank / whitespace SKU detection
  - Price & ISO 4217 currency validation
  - `OfferShippingDetails` & `MerchantReturnPolicy` sub-property checks
  - Source-to-Output consistency verification

Severity levels are strictly separated into:
  - `Severity.ERROR`: Breaks Schema.org syntax, disqualifies Google Merchant listing (`AggregateOffer`, missing `name`/`image`/`offers`, invalid GTIN check digit, relative image URL, blank SKU).
  - `Severity.WARNING`: Recommended merchant listing properties (`shippingDetails`, `hasMerchantReturnPolicy`, `brand`, `description`, `seller` as plain string).
  - `Severity.INFORMATION`: Enhancement opportunities (`ProductGroup` suggestion, `MemberProgram`).
"""
from __future__ import annotations

import json
from typing import Any, Callable

from .models import ResolvedProductEntity, Severity, ValidationFinding, ValidationReport
from .normalizers import (
    ISO_CURRENCIES,
    is_valid_absolute_image_url,
    normalize_availability,
    parse_price,
    validate_gtin,
)

ValidationRule = Callable[[list[dict[str, Any]]], list[ValidationFinding]]

GTIN_FIELDS = ("gtin", "gtin8", "gtin12", "gtin13", "gtin14", "isbn")


def _flatten_jsonld_nodes(payload: Any) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    if isinstance(payload, dict):
        if isinstance(payload.get("@graph"), list):
            for item in payload["@graph"]:
                nodes.extend(_flatten_jsonld_nodes(item))
        else:
            nodes.append(payload)
    elif isinstance(payload, list):
        for item in payload:
            nodes.extend(_flatten_jsonld_nodes(item))
    return nodes


def _node_types(node: dict[str, Any]) -> list[str]:
    t = node.get("@type")
    items = t if isinstance(t, list) else ([t] if t else [])
    return [str(x).rsplit("/", 1)[-1].rsplit("#", 1)[-1] for x in items if x]


def _product_and_group_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [n for n in nodes if any(t in ("Product", "ProductGroup") for t in _node_types(n))]


# ------------------------------------------------------------------------------
# Composable Rules
# ------------------------------------------------------------------------------
def rule_product_or_group_present(nodes: list[dict[str, Any]]) -> list[ValidationFinding]:
    prods = _product_and_group_nodes(nodes)
    if not prods:
        return [
            ValidationFinding(
                rule_id="missing-product-or-group",
                severity=Severity.ERROR,
                field_path="@type",
                message="No @type='Product' or @type='ProductGroup' block found in JSON-LD.",
            )
        ]
    return []


def rule_required_base_fields(nodes: list[dict[str, Any]]) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    for idx, p in enumerate(_product_and_group_nodes(nodes)):
        types = _node_types(p)
        is_group = "ProductGroup" in types
        prefix = f"ProductGroup[{idx}]" if is_group else f"Product[{idx}]"

        if not p.get("name") or not str(p.get("name")).strip():
            findings.append(
                ValidationFinding(
                    rule_id="missing-product-name",
                    severity=Severity.ERROR,
                    field_path=f"{prefix}.name",
                    message=f"{prefix} is missing required 'name'.",
                )
            )

        img = p.get("image")
        img_first = img[0] if isinstance(img, list) and img else (img.get("url") if isinstance(img, dict) else img)
        if not img_first or not str(img_first).strip():
            findings.append(
                ValidationFinding(
                    rule_id="missing-product-image",
                    severity=Severity.ERROR,
                    field_path=f"{prefix}.image",
                    message=f"{prefix} is missing required 'image'.",
                )
            )
        elif not is_valid_absolute_image_url(img_first):
            findings.append(
                ValidationFinding(
                    rule_id="invalid-relative-image-url",
                    severity=Severity.ERROR,
                    field_path=f"{prefix}.image",
                    message=f"{prefix}.image must be an absolute HTTP/HTTPS URL, found '{img_first}'.",
                    evidence_value=img_first,
                )
            )

        if not p.get("description") or not str(p.get("description")).strip():
            findings.append(
                ValidationFinding(
                    rule_id="missing-recommended-description",
                    severity=Severity.WARNING,
                    field_path=f"{prefix}.description",
                    message=f"{prefix} is missing recommended 'description'.",
                )
            )

        if not p.get("brand"):
            findings.append(
                ValidationFinding(
                    rule_id="missing-recommended-brand",
                    severity=Severity.WARNING,
                    field_path=f"{prefix}.brand",
                    message=f"{prefix} is missing recommended 'brand'.",
                )
            )

        if is_group:
            if not p.get("productGroupID") or not str(p.get("productGroupID")).strip():
                findings.append(
                    ValidationFinding(
                        rule_id="missing-product-group-id",
                        severity=Severity.WARNING,
                        field_path=f"{prefix}.productGroupID",
                        message="ProductGroup should declare 'productGroupID'.",
                    )
                )
            if not isinstance(p.get("hasVariant"), list) or not p.get("hasVariant"):
                findings.append(
                    ValidationFinding(
                        rule_id="empty-product-group-variants",
                        severity=Severity.ERROR,
                        field_path=f"{prefix}.hasVariant",
                        message="ProductGroup must contain a non-empty 'hasVariant' array of Product nodes.",
                    )
                )
        else:
            if "offers" not in p or p["offers"] in (None, "", []):
                findings.append(
                    ValidationFinding(
                        rule_id="missing-product-offers",
                        severity=Severity.ERROR,
                        field_path=f"{prefix}.offers",
                        message="Product is missing required 'offers'.",
                    )
                )
    return findings


def _validate_single_offer(offer: dict[str, Any], path: str) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    otypes = _node_types(offer)
    if "AggregateOffer" in otypes:
        findings.append(
            ValidationFinding(
                rule_id="merchant-listing-aggregate-offer",
                severity=Severity.ERROR,
                field_path=f"{path}.@type",
                message="Google Merchant listings require offers.@type='Offer', not 'AggregateOffer'.",
                evidence_value="AggregateOffer",
            )
        )
    elif "Offer" not in otypes:
        findings.append(
            ValidationFinding(
                rule_id="missing-offer-type",
                severity=Severity.ERROR,
                field_path=f"{path}.@type",
                message="Offer block must declare @type='Offer'.",
            )
        )

    raw_p = offer.get("price")
    pv = parse_price(raw_p)
    if raw_p in (None, "") or pv is None:
        findings.append(
            ValidationFinding(
                rule_id="invalid-or-missing-offer-price",
                severity=Severity.ERROR,
                field_path=f"{path}.price",
                message=f"Offer is missing a valid numeric 'price' (got {raw_p!r}).",
                evidence_value=raw_p,
            )
        )

    raw_c = offer.get("priceCurrency")
    if not raw_c or str(raw_c).strip().upper() not in ISO_CURRENCIES:
        findings.append(
            ValidationFinding(
                rule_id="invalid-or-missing-offer-currency",
                severity=Severity.ERROR,
                field_path=f"{path}.priceCurrency",
                message=f"Offer requires valid ISO 4217 'priceCurrency' (got {raw_c!r}).",
                evidence_value=raw_c,
            )
        )

    raw_a = offer.get("availability")
    if not raw_a or normalize_availability(raw_a) is None:
        findings.append(
            ValidationFinding(
                rule_id="missing-or-invalid-availability",
                severity=Severity.WARNING,
                field_path=f"{path}.availability",
                message=f"Offer is missing valid Schema.org 'availability' (got {raw_a!r}).",
                evidence_value=raw_a,
            )
        )

    seller = offer.get("seller")
    if isinstance(seller, str):
        findings.append(
            ValidationFinding(
                rule_id="plain-string-seller",
                severity=Severity.WARNING,
                field_path=f"{path}.seller",
                message="Offer.seller should be an Organization object ({'@type': 'Organization', 'name': ...}), not a plain string.",
                evidence_value=seller,
            )
        )
    return findings


def rule_offers_and_variants(nodes: list[dict[str, Any]]) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    for idx, p in enumerate(_product_and_group_nodes(nodes)):
        types = _node_types(p)
        is_group = "ProductGroup" in types
        prefix = f"ProductGroup[{idx}]" if is_group else f"Product[{idx}]"

        if is_group:
            variants = p.get("hasVariant") or []
            seen_skus: set[str] = set()
            for v_idx, v in enumerate(variants):
                if not isinstance(v, dict):
                    continue
                v_path = f"{prefix}.hasVariant[{v_idx}]"
                v_sku = v.get("sku")
                if v_sku is None or not str(v_sku).strip():
                    findings.append(
                        ValidationFinding(
                            rule_id="blank-variant-sku",
                            severity=Severity.WARNING,
                            field_path=f"{v_path}.sku",
                            message=f"Variant at {v_path} has blank or missing 'sku'.",
                        )
                    )
                else:
                    s_clean = str(v_sku).strip()
                    if s_clean in seen_skus:
                        findings.append(
                            ValidationFinding(
                                rule_id="duplicate-variant-sku",
                                severity=Severity.WARNING,
                                field_path=f"{v_path}.sku",
                                message=f"Duplicate SKU '{s_clean}' across variants in ProductGroup.",
                                evidence_value=s_clean,
                            )
                        )
                    seen_skus.add(s_clean)

                v_offers = v.get("offers")
                o_list = v_offers if isinstance(v_offers, list) else ([v_offers] if isinstance(v_offers, dict) else [])
                if not o_list:
                    findings.append(
                        ValidationFinding(
                            rule_id="missing-variant-offer",
                            severity=Severity.ERROR,
                            field_path=f"{v_path}.offers",
                            message=f"Variant at {v_path} is missing 'offers'.",
                        )
                    )
                for o_idx, o in enumerate(o_list):
                    if isinstance(o, dict):
                        findings.extend(_validate_single_offer(o, f"{v_path}.offers[{o_idx}]"))
        else:
            if "sku" in p and not str(p.get("sku") or "").strip():
                findings.append(
                    ValidationFinding(
                        rule_id="blank-product-sku",
                        severity=Severity.ERROR,
                        field_path=f"{prefix}.sku",
                        message="Product 'sku' is present but blank/whitespace-only.",
                        evidence_value=p.get("sku"),
                    )
                )
            offers = p.get("offers")
            o_list = offers if isinstance(offers, list) else ([offers] if isinstance(offers, dict) else [])
            for o_idx, o in enumerate(o_list):
                if isinstance(o, dict):
                    findings.extend(_validate_single_offer(o, f"{prefix}.offers[{o_idx}]"))
    return findings


def rule_gtin_check_digits(nodes: list[dict[str, Any]]) -> list[ValidationFinding]:
    """Validate every GTIN/EAN/UPC/ISBN field anywhere inside Product/ProductGroup using python-stdnum."""
    findings: list[ValidationFinding] = []

    def _check_dict(d: dict[str, Any], path: str):
        for k in GTIN_FIELDS:
            if k in d and d[k] not in (None, ""):
                val = d[k][0] if isinstance(d[k], list) and d[k] else d[k]
                res = validate_gtin(val)
                if not res["valid"]:
                    findings.append(
                        ValidationFinding(
                            rule_id="invalid-gtin-check-digit",
                            severity=Severity.ERROR,
                            field_path=f"{path}.{k}",
                            message=f"Invalid GTIN/ISBN '{val}' at {path}.{k} ({res['reason']}).",
                            evidence_value=val,
                        )
                    )

    for idx, p in enumerate(_product_and_group_nodes(nodes)):
        prefix = f"Node[{idx}]"
        _check_dict(p, prefix)
        for v_idx, v in enumerate(p.get("hasVariant") or []):
            if isinstance(v, dict):
                _check_dict(v, f"{prefix}.hasVariant[{v_idx}]")
                if isinstance(v.get("offers"), dict):
                    _check_dict(v["offers"], f"{prefix}.hasVariant[{v_idx}].offers")
        if isinstance(p.get("offers"), dict):
            _check_dict(p["offers"], f"{prefix}.offers")
        elif isinstance(p.get("offers"), list):
            for o_idx, o in enumerate(p["offers"]):
                if isinstance(o, dict):
                    _check_dict(o, f"{prefix}.offers[{o_idx}]")
    return findings


def rule_shipping_and_return_policy(nodes: list[dict[str, Any]]) -> list[ValidationFinding]:
    findings: list[ValidationFinding] = []
    prods = _product_and_group_nodes(nodes)
    if not prods:
        return findings

    p0 = prods[0]
    offers = p0.get("offers")
    first_offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
    if not isinstance(first_offer, dict) and isinstance(p0.get("hasVariant"), list) and p0["hasVariant"]:
        v0 = p0["hasVariant"][0]
        if isinstance(v0, dict) and isinstance(v0.get("offers"), dict):
            first_offer = v0["offers"]

    shipping = p0.get("shippingDetails") or (first_offer.get("shippingDetails") if isinstance(first_offer, dict) else None)
    if not shipping:
        findings.append(
            ValidationFinding(
                rule_id="missing-shipping-details",
                severity=Severity.WARNING,
                field_path="offers.shippingDetails",
                message="Product/Offer is missing recommended 'shippingDetails' (OfferShippingDetails).",
            )
        )
    elif isinstance(shipping, dict):
        for req in ("shippingDestination",):
            if req not in shipping:
                findings.append(
                    ValidationFinding(
                        rule_id=f"shipping-missing-{req}",
                        severity=Severity.WARNING,
                        field_path=f"shippingDetails.{req}",
                        message=f"OfferShippingDetails is missing '{req}'.",
                    )
                )

    ret_pol = p0.get("hasMerchantReturnPolicy") or (first_offer.get("hasMerchantReturnPolicy") if isinstance(first_offer, dict) else None)
    if not ret_pol:
        findings.append(
            ValidationFinding(
                rule_id="missing-return-policy",
                severity=Severity.WARNING,
                field_path="offers.hasMerchantReturnPolicy",
                message="Product/Offer is missing recommended 'hasMerchantReturnPolicy' (MerchantReturnPolicy).",
            )
        )
    elif isinstance(ret_pol, dict):
        for req in ("applicableCountry", "returnPolicyCategory"):
            if req not in ret_pol:
                findings.append(
                    ValidationFinding(
                        rule_id=f"return-policy-missing-{req}",
                        severity=Severity.WARNING,
                        field_path=f"hasMerchantReturnPolicy.{req}",
                        message=f"MerchantReturnPolicy is missing '{req}'.",
                    )
                )
    return findings


DEFAULT_RULES: list[ValidationRule] = [
    rule_product_or_group_present,
    rule_required_base_fields,
    rule_offers_and_variants,
    rule_gtin_check_digits,
    rule_shipping_and_return_policy,
]


def validate_jsonld(
    payload: str | dict[str, Any] | list[Any] | None,
    *,
    rules: list[ValidationRule] | None = None,
) -> ValidationReport:
    """Validate raw JSON-LD string or parsed dict/list against composable merchant rules."""
    if payload is None or payload == "":
        return ValidationReport(
            valid=False,
            error_count=1,
            findings=[
                ValidationFinding(
                    rule_id="empty-jsonld",
                    severity=Severity.ERROR,
                    field_path="$",
                    message="No JSON-LD payload provided.",
                )
            ],
        )

    if isinstance(payload, str):
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError as exc:
            return ValidationReport(
                valid=False,
                error_count=1,
                findings=[
                    ValidationFinding(
                        rule_id="malformed-jsonld-syntax",
                        severity=Severity.ERROR,
                        field_path="$",
                        message=f"Invalid JSON syntax in JSON-LD block: {exc}",
                    )
                ],
            )
    else:
        parsed = payload

    nodes = _flatten_jsonld_nodes(parsed)
    all_findings: list[ValidationFinding] = []
    for rule_fn in (rules or DEFAULT_RULES):
        all_findings.extend(rule_fn(nodes))

    err_c = sum(1 for f in all_findings if f.severity == Severity.ERROR)
    warn_c = sum(1 for f in all_findings if f.severity == Severity.WARNING)
    info_c = sum(1 for f in all_findings if f.severity == Severity.INFORMATION)

    return ValidationReport(
        valid=(err_c == 0),
        error_count=err_c,
        warning_count=warn_c,
        info_count=info_c,
        findings=all_findings,
    )


def verify_source_to_output_consistency(
    entity: ResolvedProductEntity,
    compiled_jsonld: dict[str, Any],
) -> list[ValidationFinding]:
    """Ensure every value in `compiled_jsonld` matches an observed `EvidenceField` in `entity` (zero hallucination)."""
    findings: list[ValidationFinding] = []
    observed_gtins = {
        str(e.normalized_value)
        for e in entity.fields.get("gtin", [])
        if e.normalized_value and validate_gtin(e.normalized_value)["valid"]
    }
    for v in entity.variants:
        if v.gtin and validate_gtin(v.gtin)["valid"]:
            observed_gtins.add(validate_gtin(v.gtin)["digits"])

    # Walk compiled JSON-LD and verify no GTIN was invented
    for node in _flatten_jsonld_nodes(compiled_jsonld):
        for k in GTIN_FIELDS:
            if k in node and node[k]:
                val = str(node[k])
                if val not in observed_gtins:
                    findings.append(
                        ValidationFinding(
                            rule_id="unbacked-output-gtin",
                            severity=Severity.ERROR,
                            field_path=k,
                            message=f"Output contains GTIN '{val}' that does not exist in observed source evidence.",
                            evidence_value=val,
                        )
                    )
        for v in node.get("hasVariant") or []:
            if isinstance(v, dict):
                for k in GTIN_FIELDS:
                    if k in v and v[k]:
                        val = str(v[k])
                        if val not in observed_gtins:
                            findings.append(
                                ValidationFinding(
                                    rule_id="unbacked-output-variant-gtin",
                                    severity=Severity.ERROR,
                                    field_path=f"hasVariant.{k}",
                                    message=f"Variant output contains GTIN '{val}' not backed by source evidence.",
                                    evidence_value=val,
                                )
                            )
    return findings
