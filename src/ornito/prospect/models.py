"""Data models for OrnitoRank polite prospect & outreach drafting."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProspectSummary(BaseModel):
    domain: str
    name: str
    cohort: str
    status: str
    overall_score: int | None = None
    grade: str | None = None
    opportunity_score: int = 0
    top_findings: list[str] = Field(default_factory=list)
    plain_findings: list[str] = Field(default_factory=list)
    has_entity_schema: bool | None = None
    has_llms_txt: bool | None = None
    has_opengraph: bool | None = None
    search_bots_blocked: list[str] = Field(default_factory=list)
    report_path: str | None = None
    email_subject: str
    email_draft: str
    dm_draft: str
    review_status: Literal["DRAFT_DO_NOT_SEND"] = "DRAFT_DO_NOT_SEND"
