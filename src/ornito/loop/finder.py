"""Opportunity Finder: merges GSC striking-distance pages, GEO/Catalog audit findings, AI Citation Gaps, and Schema Drift."""
from __future__ import annotations

import hashlib
from typing import Any

from ornito.audit.unified import UnifiedAuditReport

from .models import GscRow, Opportunity


def _opp_id(prefix: str, key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def _is_brand_query(query: str, brand_terms: list[str]) -> bool:
    q = query.lower().strip()
    return any(term.lower().strip() in q for term in brand_terms if term.strip())


def find_opportunities(
    gsc_rows: list[GscRow],
    *,
    brand_terms: list[str],
    audit_reports: list[UnifiedAuditReport] | None = None,
    visibility_summary: dict[str, Any] | None = None,
    drift_findings: list[dict[str, Any]] | None = None,
    min_impressions: int = 50,
    pos_min: float = 4.0,
    pos_max: float = 15.0,
) -> list[Opportunity]:
    """Identify and rank highest-leverage SEO + GEO opportunities."""
    opps: list[Opportunity] = []

    for row in gsc_rows:
        if _is_brand_query(row.query, brand_terms):
            continue
        if row.impressions < min_impressions:
            continue
        if not (pos_min <= row.position <= pos_max):
            continue
        priority = min(100.0, round((row.impressions / 20.0) + (16.0 - row.position) * 3.5, 1))
        opps.append(
            Opportunity(
                id=_opp_id("gsc", f"{row.page}|{row.query}"),
                source="gsc_striking_distance",
                target_url=row.page,
                action="update_title_meta",
                title=f"Align title/meta & internal links for '{row.query}' (pos {row.position:.1f}, {row.impressions} imp)",
                priority_score=priority,
                payload={
                    "query": row.query,
                    "position": row.position,
                    "impressions": row.impressions,
                    "clicks": row.clicks,
                },
            )
        )

    for rep in audit_reports or []:
        for finding in rep.top_findings:
            sev = str(finding.get("severity", "INFO"))
            if sev not in ("ERROR", "WARNING"):
                continue
            code = str(finding.get("code", ""))
            action = "apply_jsonld_patch" if finding.get("source") == "catalog" or "SCHEMA" in code else "review_technical_geo"
            base_prio = 85.0 if sev == "ERROR" else 65.0
            opps.append(
                Opportunity(
                    id=_opp_id("aud", f"{rep.url}|{code}"),
                    source="audit_finding",
                    target_url=rep.url,
                    action=action,
                    title=f"[{code}] {finding.get('message', '')}",
                    priority_score=base_prio,
                    payload={
                        "code": code,
                        "severity": sev,
                        "recommendation": finding.get("recommendation", ""),
                        "compiled_jsonld": rep.compiled_jsonld if action == "apply_jsonld_patch" else None,
                    },
                )
            )

    if visibility_summary:
        for gap in visibility_summary.get("citation_gaps", []):
            cited = gap.get("cited_domains") or []
            prompt = str(gap.get("prompt") or "")
            opps.append(
                Opportunity(
                    id=_opp_id("cit", f"{gap.get('engine')}|{prompt}"),
                    source="citation_gap",
                    target_url=f"citation-gap://{','.join(cited[:3]) or 'third-party'}",
                    action="close_citation_gap",
                    title=f"Absent on '{prompt}' while AI cites {', '.join(cited[:3]) or 'competitors'}",
                    priority_score=78.0,
                    payload=dict(gap),
                )
            )

    for df in drift_findings or []:
        rule_id = str(df.get("rule_id") or "DRIFT")
        url = str(df.get("url") or "")
        opps.append(
            Opportunity(
                id=_opp_id("drf", f"{url}|{rule_id}"),
                source="schema_drift",
                target_url=url,
                action="restore_schema_baseline",
                title=f"Schema drift [{rule_id}]: {df.get('message', '')}",
                priority_score=92.0 if df.get("severity") == "ERROR" else 72.0,
                payload=dict(df),
            )
        )

    opps.sort(key=lambda o: o.priority_score, reverse=True)
    return opps
