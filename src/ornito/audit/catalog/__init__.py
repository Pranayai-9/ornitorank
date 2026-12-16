"""Ornito Deterministic E-Commerce Catalog Compilation Gap Engine."""
from .compiler import compile_fixes, render_csv_string
from .drift import capture_baseline, compare_to_baseline
from .extract import detect_platform, extract_multi_source, page_signals
from .gap_engine import analyze_compilation_gaps
from .models import (
    CrawlStatus,
    EvidenceField,
    FixSuggestion,
    GapFinding,
    GapState,
    MatchConfidence,
    MultiSourceExtractionBundle,
    ResolvedProductEntity,
    ResolvedVariant,
    Severity,
    SourceProductRecord,
    SourceType,
    ValidationFinding,
    ValidationReport,
)
from .normalizers import validate_gtin
from .pipeline import PDPAnalysisReport, analyze_pdp, fetch_and_analyze_url
from .resolution import resolve_product_entity
from .ucp import check_ucp_opportunity, parse_ucp_profile
from .validation import validate_jsonld, verify_source_to_output_consistency

__all__ = [
    "CrawlStatus",
    "EvidenceField",
    "FixSuggestion",
    "GapFinding",
    "GapState",
    "MatchConfidence",
    "MultiSourceExtractionBundle",
    "PDPAnalysisReport",
    "ResolvedProductEntity",
    "ResolvedVariant",
    "Severity",
    "SourceProductRecord",
    "SourceType",
    "ValidationFinding",
    "ValidationReport",
    "analyze_compilation_gaps",
    "analyze_pdp",
    "capture_baseline",
    "check_ucp_opportunity",
    "compare_to_baseline",
    "compile_fixes",
    "detect_platform",
    "extract_multi_source",
    "fetch_and_analyze_url",
    "page_signals",
    "parse_ucp_profile",
    "render_csv_string",
    "resolve_product_entity",
    "validate_gtin",
    "validate_jsonld",
    "verify_source_to_output_consistency",
]
