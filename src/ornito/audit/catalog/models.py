"""Type-safe, evidence-first Pydantic models for Ornito Intelligence Engine.

Every extracted value, resolved entity, compilation gap finding, validation rule result,
and generated fix is traceable to its raw observed source evidence.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SourceType(str, Enum):
    JSON_LD = "json_ld"
    MICRODATA = "microdata"
    RDFA = "rdfa"
    OPENGRAPH = "opengraph"
    EMBEDDED_JS = "embedded_js"
    SHOPIFY_API = "shopify_api"
    WOOCOMMERCE_API = "woocommerce_api"
    VISIBLE_HTML = "visible_html"
    FEED_XML = "feed_xml"


classExtractionMethod = str  # e.g. "extruct.json-ld", "chompjs.__NEXT_DATA__", "regex.shipping"


class GapState(str, Enum):
    COMPILATION_GAP = "COMPILATION_GAP"
    TRULY_MISSING = "TRULY_MISSING"
    CONFLICTING_DATA = "CONFLICTING_DATA"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    AUTO_FIX_SAFE = "AUTO_FIX_SAFE"
    USER_INPUT_REQUIRED = "USER_INPUT_REQUIRED"
    VALID_PRESENT = "VALID_PRESENT"


class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFORMATION = "INFORMATION"


class MatchConfidence(str, Enum):
    EXACT_ID = "EXACT_ID"              # Matched by GTIN, SKU, Variant ID, or canonical URL
    HIGH_COMPOSITE = "HIGH_COMPOSITE"  # Matched by normalized URL + Brand + Price/Option
    AMBIGUOUS = "AMBIGUOUS"            # Title-only or conflicting signals — do NOT auto-merge
    UNMATCHED = "UNMATCHED"


class CrawlStatus(str, Enum):
    OK = "OK"
    BLOCKED_WAF = "BLOCKED_WAF"
    BLOCKED_ROBOTS = "BLOCKED_ROBOTS"
    RATE_LIMITED_429 = "RATE_LIMITED_429"
    HTTP_ERROR = "HTTP_ERROR"
    TIMEOUT = "TIMEOUT"
    TLS_ERROR = "TLS_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"
    JS_RENDER_REQUIRED = "JS_RENDER_REQUIRED"


class EvidenceField(BaseModel):
    """A single extracted observation from a specific source layer. Raw value is never discarded."""
    field_name: str
    raw_value: Any
    normalized_value: Any
    source_type: SourceType
    source_url: str
    source_locator: str = Field(
        default="",
        description="CSS selector, JSON path, script id, or API key path (e.g. 'script#__NEXT_DATA__.props.pageProps.product')",
    )
    extraction_method: str
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    extracted_at: str = Field(default_factory=utc_now_iso)
    raw_snippet: str = Field(default="", description="Verbatim excerpt from source (max 400 chars)")


class ExtractedVariantRecord(BaseModel):
    """A variant observed within a single source layer before cross-source resolution."""
    source_type: SourceType
    source_url: str
    source_locator: str = ""
    variant_id: str | None = None
    sku: str | None = None
    gtin: str | None = None
    mpn: str | None = None
    title: str | None = None
    price: float | None = None
    currency: str | None = None
    availability: str | None = None  # Normalized to Schema.org URL or status string
    image_url: str | None = None
    url: str | None = None
    options: dict[str, str] = Field(default_factory=dict)  # e.g. {"size": "W32 / L32", "color": "Indigo"}
    evidence: dict[str, EvidenceField] = Field(default_factory=dict)


class SourceProductRecord(BaseModel):
    """Product data extracted from one specific layer (e.g. JSON-LD, Microdata, Embedded JS, or Shopify JSON)."""
    source_type: SourceType
    source_url: str
    source_locator: str = ""
    product_id: str | None = None
    group_id: str | None = None
    canonical_url: str | None = None
    name: EvidenceField | None = None
    description: EvidenceField | None = None
    brand: EvidenceField | None = None
    sku: EvidenceField | None = None
    gtin: EvidenceField | None = None
    mpn: EvidenceField | None = None
    price: EvidenceField | None = None
    currency: EvidenceField | None = None
    availability: EvidenceField | None = None
    image_url: EvidenceField | None = None
    shipping_details: EvidenceField | None = None
    return_policy: EvidenceField | None = None
    material: EvidenceField | None = None
    variants: list[ExtractedVariantRecord] = Field(default_factory=list)
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class MultiSourceExtractionBundle(BaseModel):
    """All observations collected across all layers for a single PDP."""
    page_url: str
    final_url: str
    platform: str
    crawl_status: CrawlStatus = CrawlStatus.OK
    extracted_at: str = Field(default_factory=utc_now_iso)
    html_sha1: str = ""
    records: list[SourceProductRecord] = Field(default_factory=list)
    malformed_jsonld_blocks: list[str] = Field(default_factory=list)
    schema_apps_detected: list[str] = Field(default_factory=list)
    is_js_shell: bool = False


class ResolvedVariant(BaseModel):
    """A variant unified across structured data and backend/JS/HTML layers."""
    canonical_key: str
    match_confidence: MatchConfidence
    matched_by: list[str] = Field(default_factory=list)  # e.g. ["sku", "variant_id"]
    variant_id: str | None = None
    sku: str | None = None
    gtin: str | None = None
    title: str | None = None
    price: float | None = None
    currency: str | None = None
    availability: str | None = None
    image_url: str | None = None
    url: str | None = None
    options: dict[str, str] = Field(default_factory=dict)
    present_in_structured_data: bool = False
    present_in_backend_or_html: bool = False
    field_observations: dict[str, list[EvidenceField]] = Field(default_factory=dict)
    conflicts: dict[str, list[EvidenceField]] = Field(default_factory=dict)


class ResolvedProductEntity(BaseModel):
    """Deterministic cross-source entity resolution result for a product page."""
    canonical_url: str
    platform: str
    match_confidence: MatchConfidence
    ambiguous_candidates: list[str] = Field(default_factory=list)
    fields: dict[str, list[EvidenceField]] = Field(
        default_factory=dict,
        description="All EvidenceField observations grouped by canonical field name",
    )
    structured_fields: dict[str, EvidenceField] = Field(
        default_factory=dict,
        description="Primary structured data observation (JSON-LD preferred, or Microdata if only Microdata)",
    )
    jsonld_fields: dict[str, EvidenceField] = Field(
        default_factory=dict,
        description="Specifically JSON-LD observations",
    )
    non_jsonld_fields: dict[str, list[EvidenceField]] = Field(
        default_factory=dict,
        description="Observations from Microdata, Embedded JS, API, OpenGraph, or Visible HTML",
    )
    variants: list[ResolvedVariant] = Field(default_factory=list)
    jsonld_variant_count: int = 0
    total_discovered_variant_count: int = 0


class GapFinding(BaseModel):
    """A single field or variant compilation gap finding with full provenance."""
    field_name: str
    state: GapState
    governance_state: GapState = Field(
        description="Either AUTO_FIX_SAFE or USER_INPUT_REQUIRED (or VALID_PRESENT when no fix needed)"
    )
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str
    structured_evidence: EvidenceField | None = None
    candidate_evidence: list[EvidenceField] = Field(default_factory=list)
    recommended_value: Any = None
    requires_merchant_approval: bool = True


class ValidationFinding(BaseModel):
    """Composable validation rule output."""
    rule_id: str
    severity: Severity
    field_path: str
    message: str
    evidence_value: Any = None


class ValidationReport(BaseModel):
    """Result of running composable validation rules on a JSON-LD / Product payload."""
    valid: bool
    error_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    findings: list[ValidationFinding] = Field(default_factory=list)


class FixSuggestion(BaseModel):
    """Deterministic, evidence-backed output generated by the Fix Compiler."""
    page_url: str
    platform: str
    compiled_at: str = Field(default_factory=utc_now_iso)
    auto_fix_safe_fields: list[str] = Field(default_factory=list)
    approval_required_fields: list[str] = Field(default_factory=list)
    truly_missing_fields: list[str] = Field(default_factory=list)
    jsonld_before: dict[str, Any] | list[Any] | None = None
    jsonld_after: dict[str, Any]
    field_provenance: dict[str, EvidenceField] = Field(
        default_factory=dict,
        description="Maps every populated JSON-LD path to the exact EvidenceField that supplied it",
    )
    csv_rows: list[dict[str, Any]] = Field(default_factory=list)
    feed_suggestions: list[dict[str, Any]] = Field(default_factory=list)
    before_validation: ValidationReport
    after_validation: ValidationReport
    source_to_output_consistent: bool = True
