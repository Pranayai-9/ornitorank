"""Polite domain prospecting, opportunity scoring, and draft-only outreach generation."""
from .models import ProspectSummary
from .outreach import draft_outreach, humanize_finding, render_prospect_html_card
from .prospector import (
    compute_opportunity_score,
    prospect_from_records,
    prospect_targets,
)

__all__ = [
    "ProspectSummary",
    "compute_opportunity_score",
    "draft_outreach",
    "humanize_finding",
    "prospect_from_records",
    "prospect_targets",
    "render_prospect_html_card",
]
