"""Phase 2: Deterministic Product & Variant Entity Resolution Layer.

Recognizes when product and variant observations from HTML, JSON-LD, Microdata,
Embedded JS, and Shopify/WooCommerce APIs belong to the same canonical product or variant.

Rules:
- Never merge records based on product title alone if canonical URLs, SKUs, or GTINs conflict.
- Represent uncertain/ambiguous matches explicitly (`MatchConfidence.AMBIGUOUS`).
- Preserve all field observations across all sources so the Compilation Gap Engine can
  detect conflicts (e.g. HTML price 1299 TL vs JSON-LD price 1399 TL) and compilation gaps.
"""
from __future__ import annotations

from urllib.parse import urlparse

from .models import (
    EvidenceField,
    ExtractedVariantRecord,
    MatchConfidence,
    MultiSourceExtractionBundle,
    ResolvedProductEntity,
    ResolvedVariant,
    SourceProductRecord,
    SourceType,
)
from .normalizers import normalize_url

FIELD_NAMES = (
    "name",
    "description",
    "brand",
    "sku",
    "gtin",
    "mpn",
    "price",
    "currency",
    "availability",
    "image_url",
    "shipping_details",
    "return_policy",
    "material",
)


def _url_path_key(u: str | None) -> str:
    if not u:
        return ""
    p = urlparse(u)
    return p.path.rstrip("/").lower()


def _records_match_primary_product(
    rec: SourceProductRecord,
    page_canonical_url: str,
    anchor_skus: set[str],
    anchor_gtins: set[str],
    anchor_ids: set[str],
) -> tuple[MatchConfidence, list[str]]:
    """Determine if `rec` belongs to the primary product on `page_canonical_url`."""
    signals: list[str] = []

    # 1. Check hard identifier overlap (GTIN, SKU, Product ID)
    rec_gtin = rec.gtin.normalized_value if rec.gtin and rec.gtin.normalized_value else None
    rec_sku = rec.sku.normalized_value if rec.sku and rec.sku.normalized_value else None
    rec_id = rec.product_id or rec.group_id

    if rec_gtin and str(rec_gtin) in anchor_gtins:
        signals.append("gtin")
    if rec_sku and str(rec_sku) in anchor_skus:
        signals.append("sku")
    if rec_id and str(rec_id) in anchor_ids:
        signals.append("product_id")

    # Also check variant-level SKU/GTIN overlap
    for v in rec.variants:
        if v.sku and v.sku in anchor_skus and "sku" not in signals:
            signals.append("variant_sku")
        if v.gtin and v.gtin in anchor_gtins and "gtin" not in signals:
            signals.append("variant_gtin")

    # 2. Check canonical URL match
    if rec.canonical_url:
        rec_path = _url_path_key(rec.canonical_url)
        page_path = _url_path_key(page_canonical_url)
        if rec_path and page_path and rec_path != page_path:
            # Explicit URL conflict (e.g. a related/upsell product block on the same page!)
            if not signals:
                return MatchConfidence.AMBIGUOUS, ["conflicting_canonical_url"]
        elif rec_path and rec_path == page_path:
            signals.append("canonical_url")
    else:
        # Embedded on the target PDP itself without a foreign URL
        signals.append("page_context")

    if any(s in signals for s in ("gtin", "sku", "product_id", "variant_sku", "variant_gtin", "canonical_url")):
        return MatchConfidence.EXACT_ID, signals

    if "page_context" in signals and any([rec.price, rec.brand, rec.shipping_details, rec.return_policy, rec.image_url]):
        return MatchConfidence.HIGH_COMPOSITE, signals

    # Title-only record without URL/ID/price/brand signals is ambiguous
    if rec.name and not any([rec.price, rec.sku, rec.gtin, rec.brand]):
        return MatchConfidence.AMBIGUOUS, ["title_only"]

    return MatchConfidence.HIGH_COMPOSITE, signals


def _resolve_variants(records: list[SourceProductRecord]) -> list[ResolvedVariant]:
    """Deterministically match variants across JSON-LD, Microdata, Embedded JS, and Shopify/API."""
    clusters: list[ResolvedVariant] = []

    def _find_matching_cluster(v: ExtractedVariantRecord) -> tuple[ResolvedVariant | None, list[str]]:
        for c in clusters:
            reasons: list[str] = []
            # 1. Exact Variant ID match
            if v.variant_id and c.variant_id and v.variant_id == c.variant_id:
                reasons.append("variant_id")
            # 2. Exact SKU match
            if v.sku and c.sku and v.sku.lower() == c.sku.lower():
                reasons.append("sku")
            # 3. Exact GTIN match
            if v.gtin and c.gtin and v.gtin == c.gtin:
                reasons.append("gtin")
            # 4. Exact variant URL (?variant=...) match
            if v.url and c.url and "?variant=" in v.url and v.url == c.url:
                reasons.append("variant_url")

            if reasons:
                return c, reasons

        # Do NOT match by title alone if there are multiple variants with different SKUs/IDs
        return None, []

    # Separate structured variants (JSON-LD/Microdata) vs backend/JS variants
    structured_records = [r for r in records if r.source_type in (SourceType.JSON_LD, SourceType.MICRODATA)]
    backend_records = [r for r in records if r.source_type not in (SourceType.JSON_LD, SourceType.MICRODATA)]

    # Seed clusters from the richest deterministic variant source first (e.g. Shopify/WooCommerce API or Embedded JS)
    ordered_records = sorted(
        records,
        key=lambda r: (
            0 if r.source_type in (SourceType.SHOPIFY_API, SourceType.WOOCOMMERCE_API, SourceType.EMBEDDED_JS) else 1,
            -len(r.variants),
        ),
    )

    all_extracted: list[ExtractedVariantRecord] = []
    for rec in ordered_records:
        all_extracted.extend(rec.variants)

    single_variant_sources = all(len(r.variants) <= 1 for r in records)
    has_unkeyed_single_ld = (
        any(len(r.variants) == 1 and not r.variants[0].sku and not r.variants[0].variant_id for r in structured_records)
        and any(len(r.variants) > 1 for r in backend_records)
    )

    for idx, v in enumerate(all_extracted):
        cluster, reasons = _find_matching_cluster(v)
        if cluster is None and single_variant_sources and len(clusters) == 1:
            c0 = clusters[0]
            sku_conflict = bool(v.sku and c0.sku and v.sku.lower() != c0.sku.lower())
            gtin_conflict = bool(v.gtin and c0.gtin and v.gtin != c0.gtin)
            if not sku_conflict and not gtin_conflict:
                cluster = c0
                reasons = ["single_product_offer"]
        elif (
            cluster is None
            and has_unkeyed_single_ld
            and v.source_type in (SourceType.JSON_LD, SourceType.MICRODATA)
            and not v.sku
            and not v.variant_id
            and clusters
        ):
            # A partial JSON-LD Product block with 1 un-SKU'd Offer represents the default/first variant of a multi-variant product
            price_match = next((c for c in clusters if c.price is not None and v.price is not None and round(c.price, 2) == round(v.price, 2)), None)
            cluster = price_match or clusters[0]
            reasons = ["partial_jsonld_default_offer"]

        is_structured = v.source_type in (SourceType.JSON_LD, SourceType.MICRODATA)
        if cluster is None:
            key = v.sku or v.variant_id or v.gtin or f"var_{idx + 1}"
            cluster = ResolvedVariant(
                canonical_key=str(key),
                match_confidence=MatchConfidence.EXACT_ID if (v.sku or v.variant_id or v.gtin) else MatchConfidence.HIGH_COMPOSITE,
                matched_by=reasons or ["initial"],
                variant_id=v.variant_id,
                sku=v.sku,
                gtin=v.gtin,
                title=v.title,
                price=v.price,
                currency=v.currency,
                availability=v.availability,
                image_url=v.image_url,
                url=v.url,
                options=dict(v.options),
                present_in_structured_data=is_structured,
                present_in_backend_or_html=not is_structured,
            )
            clusters.append(cluster)
        else:
            for r in reasons:
                if r not in cluster.matched_by:
                    cluster.matched_by.append(r)
            cluster.present_in_structured_data = cluster.present_in_structured_data or is_structured
            cluster.present_in_backend_or_html = cluster.present_in_backend_or_html or (not is_structured)
            cluster.variant_id = cluster.variant_id or v.variant_id
            cluster.sku = cluster.sku or v.sku
            cluster.gtin = cluster.gtin or v.gtin
            cluster.title = cluster.title or v.title
            if cluster.price is None and v.price is not None:
                cluster.price = v.price
            cluster.currency = cluster.currency or v.currency
            cluster.availability = cluster.availability or v.availability
            cluster.url = cluster.url or v.url
            if v.options and not cluster.options:
                cluster.options = dict(v.options)

        for fname, ev in v.evidence.items():
            obs_list = cluster.field_observations.setdefault(fname, [])
            obs_list.append(ev)

    # Detect variant-level price conflicts
    for c in clusters:
        price_obs = c.field_observations.get("price", [])
        distinct_prices = {round(float(e.normalized_value), 2) for e in price_obs if e.normalized_value is not None}
        if len(distinct_prices) > 1:
            c.conflicts["price"] = price_obs

    return clusters


def resolve_product_entity(bundle: MultiSourceExtractionBundle) -> ResolvedProductEntity:
    """Resolve all extracted records in `bundle` into a canonical `ResolvedProductEntity`."""
    canonical_url = normalize_url(bundle.final_url or bundle.page_url) or bundle.page_url

    # Seed anchor identifiers from reliable page-bound sources (Shopify API, Embedded JS, Canonical link, or primary JSON-LD)
    anchor_skus: set[str] = set()
    anchor_gtins: set[str] = set()
    anchor_ids: set[str] = set()

    for rec in bundle.records:
        if rec.source_type in (SourceType.SHOPIFY_API, SourceType.WOOCOMMERCE_API, SourceType.EMBEDDED_JS, SourceType.JSON_LD):
            if rec.canonical_url and _url_path_key(rec.canonical_url) not in ("", _url_path_key(canonical_url)):
                continue
            if rec.sku and rec.sku.normalized_value:
                anchor_skus.add(str(rec.sku.normalized_value))
            if rec.gtin and rec.gtin.normalized_value:
                anchor_gtins.add(str(rec.gtin.normalized_value))
            if rec.product_id:
                anchor_ids.add(str(rec.product_id))
            for v in rec.variants:
                if v.sku:
                    anchor_skus.add(v.sku)
                if v.gtin:
                    anchor_gtins.add(v.gtin)

    accepted_records: list[SourceProductRecord] = []
    ambiguous_candidates: list[str] = []
    overall_confidence = MatchConfidence.HIGH_COMPOSITE

    for rec in bundle.records:
        conf, reasons = _records_match_primary_product(rec, canonical_url, anchor_skus, anchor_gtins, anchor_ids)
        if conf == MatchConfidence.AMBIGUOUS:
            ambiguous_candidates.append(f"{rec.source_type.value}:{rec.source_locator} ({','.join(reasons)})")
            # If the ONLY reason is title_only on visible HTML H1, we can still keep H1 as low-priority name evidence,
            # but if it has a conflicting canonical URL (e.g. a related product card), we reject merging it!
            if "conflicting_canonical_url" in reasons:
                continue
        if conf == MatchConfidence.EXACT_ID:
            overall_confidence = MatchConfidence.EXACT_ID
        accepted_records.append(rec)

    entity = ResolvedProductEntity(
        canonical_url=canonical_url,
        platform=bundle.platform,
        match_confidence=overall_confidence if not ambiguous_candidates else (
            MatchConfidence.EXACT_ID if overall_confidence == MatchConfidence.EXACT_ID else MatchConfidence.AMBIGUOUS
        ),
        ambiguous_candidates=ambiguous_candidates,
    )

    for rec in accepted_records:
        for fname in FIELD_NAMES:
            ev: EvidenceField | None = getattr(rec, fname, None)
            if ev is None:
                continue
            entity.fields.setdefault(fname, []).append(ev)
            if rec.source_type == SourceType.JSON_LD:
                entity.jsonld_fields.setdefault(fname, ev)
                entity.structured_fields.setdefault(fname, ev)
            elif rec.source_type == SourceType.MICRODATA:
                entity.structured_fields.setdefault(fname, ev)
                entity.non_jsonld_fields.setdefault(fname, []).append(ev)
            else:
                entity.non_jsonld_fields.setdefault(fname, []).append(ev)

    # Resolve variants across accepted records
    entity.variants = _resolve_variants(accepted_records)

    # Count JSON-LD variants vs total discovered variants
    jsonld_var_count = 0
    for rec in accepted_records:
        if rec.source_type == SourceType.JSON_LD:
            jsonld_var_count = max(jsonld_var_count, len(rec.variants))
    entity.jsonld_variant_count = jsonld_var_count

    non_ld_max = 0
    for rec in accepted_records:
        if rec.source_type != SourceType.JSON_LD:
            non_ld_max = max(non_ld_max, len(rec.variants))
    entity.total_discovered_variant_count = max(len(entity.variants), jsonld_var_count, non_ld_max)

    return entity
