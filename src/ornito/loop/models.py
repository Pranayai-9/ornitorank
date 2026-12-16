"""Pydantic models and safety constants for the Self-Driving SEO + GEO Loop."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

FORBIDDEN_ACTIONS = frozenset(
    {
        "modify_robots_disallow",
        "delete_page",
        "edit_tracking_script",
        "fabricate_gtin",
    }
)


class GscRow(BaseModel):
    page: str
    query: str
    clicks: int = 0
    impressions: int = 0
    ctr: float = 0.0
    position: float = 0.0


class Opportunity(BaseModel):
    id: str
    source: Literal["gsc_striking_distance", "audit_finding", "citation_gap", "schema_drift"]
    target_url: str
    action: str
    title: str
    priority_score: float
    payload: dict[str, Any] = Field(default_factory=dict)


class DraftPatch(BaseModel):
    opportunity_id: str
    target_url: str
    action: str
    title: str
    patch_type: Literal["auto_safe", "manual_review"]
    reason: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


class RollingDraft(BaseModel):
    draft_id: str
    status: Literal["PENDING", "APPROVED", "REJECTED"] = "PENDING"
    created_at: str
    approved_at: str | None = None
    approved_by: str | None = None
    auto_patches: list[DraftPatch] = Field(default_factory=list)
    manual_review_items: list[DraftPatch] = Field(default_factory=list)


class WatchResult(BaseModel):
    watch_id: int
    draft_id: str
    url: str
    verdict: Literal["HEALTHY", "WATCHING", "WARNING", "ROLLBACK_RECOMMENDED"]
    days_elapsed: int
    http_status: int
    baseline_clicks: int
    current_clicks: int
    click_delta_pct: float | None = None
    reasons: list[str] = Field(default_factory=list)
    checked_at: str
