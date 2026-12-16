"""Polite opportunity scorer, prospect batch runner, and HTML card exporter."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

from ornito.benchmark.runner import BenchmarkRecord, audit_single_target

from .models import ProspectSummary
from .outreach import draft_outreach, humanize_finding, render_prospect_html_card


def compute_opportunity_score(record: BenchmarkRecord) -> int:
    """Rank outreach priority (0-100) for reachable sites with high-leverage fixable gaps."""
    if record.status != "ok" or record.overall_score is None:
        return 0

    codes = set(record.top_finding_codes)
    pts = 0
    if "META_NOINDEX" in codes:
        pts += 35
    if record.search_bots_blocked or "SEARCH_BOTS_BLOCKED" in codes:
        pts += 30
    if record.has_entity_schema is False or "MISSING_ENTITY_SCHEMA" in codes:
        pts += 28
    if record.has_llms_txt is False or "LLMS_TXT_MISSING" in codes or "EMPTY_LLMS_TXT" in codes:
        pts += 18
    if "MISSING_OPENGRAPH" in codes or record.has_opengraph is False:
        pts += 10
    if "MISSING_META_DESCRIPTION" in codes:
        pts += 10
    if "MISSING_CANONICAL" in codes:
        pts += 8
    if "MISSING_TITLE" in codes:
        pts += 12
    if record.overall_score < 85:
        pts += 15
    return min(100, pts)


def prospect_from_records(
    records: list[BenchmarkRecord],
    *,
    reports_dir: Path | None = None,
    locale: str = "en",
) -> list[ProspectSummary]:
    """Build prioritized ProspectSummary objects (+ HTML cards if reports_dir is set)."""
    if reports_dir is not None:
        reports_dir.mkdir(parents=True, exist_ok=True)

    summaries: list[ProspectSummary] = []
    for rec in records:
        opp = compute_opportunity_score(rec)
        codes = list(rec.top_finding_codes[:5])
        if rec.has_llms_txt is False and "LLMS_TXT_MISSING" not in codes and rec.status == "ok":
            codes.append("LLMS_TXT_MISSING")

        plain = [humanize_finding(c, locale=locale) for c in codes[:3]]
        report_file: Path | None = None
        report_filename: str | None = None
        if reports_dir is not None and rec.status == "ok":
            report_filename = f"{rec.domain}.html"
            report_file = reports_dir / report_filename
            report_file.write_text(
                render_prospect_html_card(rec, plain),
                encoding="utf-8",
            )

        subj, email_body, dm_body = draft_outreach(
            rec,
            opp,
            locale=locale,
            report_filename=report_filename,
        )
        summaries.append(
            ProspectSummary(
                domain=rec.domain,
                name=rec.name,
                cohort=rec.cohort,
                status=rec.status,
                overall_score=rec.overall_score,
                grade=rec.grade,
                opportunity_score=opp,
                top_findings=codes,
                plain_findings=plain,
                has_entity_schema=rec.has_entity_schema,
                has_llms_txt=rec.has_llms_txt,
                has_opengraph=rec.has_opengraph,
                search_bots_blocked=rec.search_bots_blocked,
                report_path=str(report_file) if report_file else None,
                email_subject=subj,
                email_draft=email_body,
                dm_draft=dm_body,
            )
        )

    summaries.sort(key=lambda s: (s.opportunity_score, -(s.overall_score or 0)), reverse=True)
    return summaries


def prospect_targets(
    targets: list[dict[str, str]],
    *,
    max_workers: int = 4,
    timeout: int = 12,
    delay_seconds: float = 0.05,
    reports_dir: Path | None = None,
    locale: str = "en",
    fetcher_fn: Callable[[dict[str, str], int], BenchmarkRecord] | None = None,
) -> list[ProspectSummary]:
    """Politely audit targets and return prioritized prospects + draft outreach."""
    def _polite_fetch(tgt: dict[str, str], to: int) -> BenchmarkRecord:
        if delay_seconds > 0:
            time.sleep(delay_seconds)
        return audit_single_target(tgt, timeout=to)

    fn = fetcher_fn or _polite_fetch
    records: list[BenchmarkRecord] = []
    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        futures = [pool.submit(fn, t, timeout) for t in targets]
        for fut in as_completed(futures):
            records.append(fut.result())

    return prospect_from_records(records, reports_dir=reports_dir, locale=locale)
