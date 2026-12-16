"""Rolling Draft Builder: consolidates safe improvements into ONE draft with hard guardrails."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .models import FORBIDDEN_ACTIONS, DraftPatch, Opportunity, RollingDraft


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _render_draft_markdown(draft: RollingDraft) -> str:
    lines = [
        f"# OrnitoRank Rolling Draft: `{draft.draft_id}`",
        "",
        f"- **Status:** `{draft.status}`",
        f"- **Created:** {draft.created_at}",
        f"- **Safe Auto-Patches:** {len(draft.auto_patches)}",
        f"- **Manual Review / Blocked Items:** {len(draft.manual_review_items)}",
        "",
    ]
    if draft.approved_by:
        lines.append(f"- **Approved By:** `{draft.approved_by}` at {draft.approved_at}")
        lines.append("")

    lines.append("## Safe Patches (One-Click Approve)")
    if not draft.auto_patches:
        lines.append("_None_")
    else:
        for i, p in enumerate(draft.auto_patches, start=1):
            lines.append(f"{i}. **[{p.action}]** `{p.target_url}` — {p.title}")
    lines.append("")

    if draft.manual_review_items:
        lines.append("## Guardrail-Blocked / Manual Review Required")
        for i, m in enumerate(draft.manual_review_items, start=1):
            lines.append(f"{i}. **[{m.action}]** `{m.target_url}` — {m.title} *(Reason: {m.reason})*")
        lines.append("")

    return "\n".join(lines)


def build_rolling_draft(
    opportunities: list[Opportunity],
    *,
    draft_id: str,
    out_dir: Path,
) -> RollingDraft:
    """Consolidate opportunities into ONE rolling draft JSON + Markdown checklist."""
    auto_patches: list[DraftPatch] = []
    manual_review_items: list[DraftPatch] = []

    for opp in opportunities:
        if opp.action in FORBIDDEN_ACTIONS:
            manual_review_items.append(
                DraftPatch(
                    opportunity_id=opp.id,
                    target_url=opp.target_url,
                    action=opp.action,
                    title=opp.title,
                    patch_type="manual_review",
                    reason=f"Blocked by OrnitoRank safety guardrail: '{opp.action}' cannot be auto-applied.",
                    payload=opp.payload,
                )
            )
        else:
            auto_patches.append(
                DraftPatch(
                    opportunity_id=opp.id,
                    target_url=opp.target_url,
                    action=opp.action,
                    title=opp.title,
                    patch_type="auto_safe",
                    reason="Safe mechanical SEO/GEO improvement.",
                    payload=opp.payload,
                )
            )

    draft = RollingDraft(
        draft_id=draft_id,
        status="PENDING",
        created_at=_utc_now(),
        auto_patches=auto_patches,
        manual_review_items=manual_review_items,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{draft_id}.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
    (out_dir / f"{draft_id}.md").write_text(_render_draft_markdown(draft), encoding="utf-8")
    return draft


def approve_draft(draft_json_path: Path, *, approver: str = "human") -> RollingDraft:
    """Transition a PENDING rolling draft to APPROVED and update both JSON and Markdown artifacts."""
    data = json.loads(draft_json_path.read_text(encoding="utf-8"))
    draft = RollingDraft.model_validate(data)
    draft.status = "APPROVED"
    draft.approved_by = approver
    draft.approved_at = _utc_now()
    draft_json_path.write_text(draft.model_dump_json(indent=2), encoding="utf-8")
    md_path = draft_json_path.with_suffix(".md")
    md_path.write_text(_render_draft_markdown(draft), encoding="utf-8")
    return draft
