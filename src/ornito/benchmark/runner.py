"""Concurrent, polite Global Benchmark runner and statistical summarizer."""
from __future__ import annotations

import statistics
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

import httpx
from pydantic import BaseModel, Field

from ornito.audit.catalog.ucp import parse_ucp_profile
from ornito.audit.geo_readiness import (
    SEARCH_BOTS,
    TRAINING_BOTS,
    is_crawler_allowed,
    parse_robots_for_bots,
)
from ornito.audit.unified import audit_bundle


class BenchmarkRecord(BaseModel):
    domain: str
    name: str
    cohort: str
    status: Literal[
        "ok",
        "blocked_waf",
        "robots_disallowed",
        "timeout",
        "http_error",
        "network_error",
    ]
    http_status: int | None = None
    overall_score: int | None = None
    grade: str | None = None
    geo_score: int | None = None
    search_bots_blocked: list[str] = Field(default_factory=list)
    training_bots_blocked: list[str] = Field(default_factory=list)
    has_entity_schema: bool | None = None
    schema_types: list[str] = Field(default_factory=list)
    has_llms_txt: bool | None = None
    has_llms_full_txt: bool | None = None
    has_opengraph: bool | None = None
    has_html_lang: bool | None = None
    sitemap_fresh: bool | None = None
    has_ucp: bool | None = None
    hreflang_count: int = 0
    top_finding_codes: list[str] = Field(default_factory=list)
    error: str | None = None
    audited_at: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_get(
    client: httpx.Client, url: str, *, max_chars: int = 262_144
) -> tuple[int | None, str | None, str | None]:
    try:
        resp = client.get(url)
        return resp.status_code, resp.text[:max_chars], None
    except httpx.TimeoutException:
        return None, None, "timeout"
    except Exception as exc:
        return None, None, str(exc)[:160]


def audit_single_target(
    target: dict[str, str], *, timeout: int = 12, delay_seconds: float = 0.0
) -> BenchmarkRecord:
    """Politely fetch and audit one public brand domain, strictly honoring robots.txt."""
    if delay_seconds > 0:
        time.sleep(delay_seconds)

    domain = target["domain"]
    name = target["name"]
    cohort = target["cohort"]
    base = f"https://{domain}"
    headers = {
        "User-Agent": "OrnitoBot/1.0 (+https://ornitorank.me/bot)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    with httpx.Client(
        headers=headers, follow_redirects=True, timeout=httpx.Timeout(timeout)
    ) as client:
        rob_status, rob_text, _ = _safe_get(client, f"{base}/robots.txt")
        robots_txt = (
            rob_text
            if (rob_status == 200 and rob_text and "<html" not in rob_text[:200].lower())
            else None
        )
        bot_map = parse_robots_for_bots(robots_txt)
        search_blocked = [b for b in SEARCH_BOTS if not bot_map[b].allowed]
        training_blocked = [b for b in TRAINING_BOTS if not bot_map[b].allowed]

        if not is_crawler_allowed(robots_txt, "OrnitoBot"):
            return BenchmarkRecord(
                domain=domain,
                name=name,
                cohort=cohort,
                status="robots_disallowed",
                http_status=rob_status,
                search_bots_blocked=search_blocked,
                training_bots_blocked=training_blocked,
                error="Disallowed by robots.txt",
                audited_at=_utc_now(),
            )

        llms_status, llms_text, _ = _safe_get(client, f"{base}/llms.txt")
        llms_txt = (
            llms_text
            if (llms_status == 200 and llms_text and "<html" not in llms_text[:200].lower())
            else None
        )

        llms_full_status, llms_full_text, _ = _safe_get(client, f"{base}/llms-full.txt")
        llms_full_txt = (
            llms_full_text
            if (
                llms_full_status == 200
                and llms_full_text
                and "<html" not in llms_full_text[:200].lower()
            )
            else None
        )

        sm_status, sm_text, _ = _safe_get(client, f"{base}/sitemap.xml")
        sitemap_xml = (
            sm_text if (sm_status == 200 and sm_text and "<url" in sm_text.lower()) else None
        )

        ucp_status, ucp_text, _ = _safe_get(client, f"{base}/.well-known/ucp")
        has_ucp = False
        if ucp_status == 200 and ucp_text and ucp_text.lstrip().startswith("{"):
            parsed_ucp = parse_ucp_profile(ucp_text)
            has_ucp = bool(parsed_ucp.get("valid_ucp"))

        home_status, home_html, home_err = _safe_get(
            client, f"{base}/", max_chars=600_000
        )
        if home_err == "timeout":
            return BenchmarkRecord(
                domain=domain,
                name=name,
                cohort=cohort,
                status="timeout",
                search_bots_blocked=search_blocked,
                training_bots_blocked=training_blocked,
                has_llms_txt=bool(llms_txt),
                has_llms_full_txt=bool(llms_full_txt),
                has_ucp=has_ucp,
                error="Homepage request timed out",
                audited_at=_utc_now(),
            )
        if home_err is not None or home_status is None:
            return BenchmarkRecord(
                domain=domain,
                name=name,
                cohort=cohort,
                status="network_error",
                search_bots_blocked=search_blocked,
                training_bots_blocked=training_blocked,
                has_llms_txt=bool(llms_txt),
                has_llms_full_txt=bool(llms_full_txt),
                has_ucp=has_ucp,
                error=home_err or "Network error",
                audited_at=_utc_now(),
            )
        if home_status in (401, 403, 406, 429):
            return BenchmarkRecord(
                domain=domain,
                name=name,
                cohort=cohort,
                status="blocked_waf",
                http_status=home_status,
                search_bots_blocked=search_blocked,
                training_bots_blocked=training_blocked,
                has_llms_txt=bool(llms_txt),
                has_llms_full_txt=bool(llms_full_txt),
                has_ucp=has_ucp,
                error=f"HTTP {home_status}",
                audited_at=_utc_now(),
            )
        if home_status >= 400 or not home_html:
            return BenchmarkRecord(
                domain=domain,
                name=name,
                cohort=cohort,
                status="http_error",
                http_status=home_status,
                search_bots_blocked=search_blocked,
                training_bots_blocked=training_blocked,
                has_llms_txt=bool(llms_txt),
                has_llms_full_txt=bool(llms_full_txt),
                has_ucp=has_ucp,
                error=f"HTTP {home_status}",
                audited_at=_utc_now(),
            )

        report = audit_bundle(
            f"{base}/",
            home_html,
            robots_txt=robots_txt,
            llms_txt=llms_txt,
            sitemap_xml=sitemap_xml,
            mode="geo",
        )
        return BenchmarkRecord(
            domain=domain,
            name=name,
            cohort=cohort,
            status="ok",
            http_status=home_status,
            overall_score=report.overall_score,
            grade=report.grade,
            geo_score=report.geo.score,
            search_bots_blocked=search_blocked,
            training_bots_blocked=training_blocked,
            has_entity_schema=report.geo.has_entity_schema,
            schema_types=report.geo.schema_types,
            has_llms_txt=report.geo.has_llms_txt,
            has_llms_full_txt=bool(llms_full_txt),
            has_opengraph=report.geo.has_opengraph,
            has_html_lang=report.geo.has_html_lang,
            sitemap_fresh=report.geo.sitemap_fresh,
            has_ucp=has_ucp,
            hreflang_count=len(report.geo.hreflang_locales),
            top_finding_codes=[str(f.get("code")) for f in report.top_findings[:5]],
            audited_at=_utc_now(),
        )


def run_benchmark(
    targets: list[dict[str, str]],
    *,
    max_workers: int = 6,
    timeout: int = 12,
    fetcher_fn: Callable[[dict[str, str], int], BenchmarkRecord] | None = None,
) -> list[BenchmarkRecord]:
    """Run benchmark audits concurrently and preserve target ordering."""
    fn = fetcher_fn or (lambda tgt, to: audit_single_target(tgt, timeout=to))
    results_by_domain: dict[str, BenchmarkRecord] = {}

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
        future_map = {pool.submit(fn, t, timeout): t for t in targets}
        for fut in as_completed(future_map):
            tgt = future_map[fut]
            try:
                rec = fut.result()
            except Exception as exc:
                rec = BenchmarkRecord(
                    domain=tgt["domain"],
                    name=tgt["name"],
                    cohort=tgt["cohort"],
                    status="network_error",
                    error=str(exc)[:160],
                    audited_at=_utc_now(),
                )
            results_by_domain[tgt["domain"]] = rec

    return [results_by_domain[t["domain"]] for t in targets]


def run_benchmark_resumable(
    targets: list[dict[str, str]],
    checkpoint_path: Path,
    *,
    max_workers: int = 6,
    timeout: int = 12,
    delay_seconds: float = 0.05,
    fetcher_fn: Callable[[dict[str, str], int], BenchmarkRecord] | None = None,
) -> list[BenchmarkRecord]:
    """Run polite benchmark audits with JSONL checkpoint resume support."""
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    completed: dict[str, BenchmarkRecord] = {}
    if checkpoint_path.exists():
        for line in checkpoint_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line_s = line.strip()
            if not line_s:
                continue
            try:
                rec = BenchmarkRecord.model_validate_json(line_s)
                completed[rec.domain] = rec
            except Exception:
                continue

    def _polite_fetch(tgt: dict[str, str], to: int) -> BenchmarkRecord:
        if delay_seconds > 0:
            time.sleep(delay_seconds)
        return audit_single_target(tgt, timeout=to)

    pending = [t for t in targets if t["domain"] not in completed]
    fn = fetcher_fn or _polite_fetch
    write_lock = threading.Lock()

    if pending:
        with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
            future_map = {pool.submit(fn, t, timeout): t for t in pending}
            for fut in as_completed(future_map):
                tgt = future_map[fut]
                try:
                    rec = fut.result()
                except Exception as exc:
                    rec = BenchmarkRecord(
                        domain=tgt["domain"],
                        name=tgt["name"],
                        cohort=tgt["cohort"],
                        status="network_error",
                        error=str(exc)[:160],
                        audited_at=_utc_now(),
                    )
                with write_lock:
                    completed[rec.domain] = rec
                    with checkpoint_path.open("a", encoding="utf-8") as fh:
                        fh.write(rec.model_dump_json() + "\n")

    return [completed[t["domain"]] for t in targets if t["domain"] in completed]


def summarize_benchmark(records: list[BenchmarkRecord]) -> dict[str, Any]:
    """Compute honest benchmark statistics without counting blocked/disallowed sites as zero scores."""
    total = len(records)
    ok_records = [r for r in records if r.status == "ok" and r.overall_score is not None]
    blocked_records = [r for r in records if r.status == "blocked_waf"]
    robots_disallowed_records = [r for r in records if r.status == "robots_disallowed"]
    error_records = [
        r for r in records if r.status in ("timeout", "http_error", "network_error")
    ]

    scores = [int(r.overall_score) for r in ok_records if r.overall_score is not None]
    mean_score = round(statistics.mean(scores), 1) if scores else 0.0
    median_score = round(float(statistics.median(scores)), 1) if scores else 0.0

    cohort_stats: dict[str, dict[str, Any]] = {}
    for cohort in sorted({r.cohort for r in records}):
        c_all = [r for r in records if r.cohort == cohort]
        c_ok = [r for r in c_all if r.status == "ok" and r.overall_score is not None]
        c_scores = [int(r.overall_score) for r in c_ok if r.overall_score is not None]
        cohort_stats[cohort] = {
            "total": len(c_all),
            "ok_count": len(c_ok),
            "mean_score": round(statistics.mean(c_scores), 1) if c_scores else 0.0,
        }

    search_blocked_cnt = sum(1 for r in records if r.search_bots_blocked)
    training_blocked_cnt = sum(1 for r in records if r.training_bots_blocked)
    known_llms = [r for r in records if r.has_llms_txt is not None]
    known_ucp = [r for r in records if r.has_ucp is not None]
    known_og = [r for r in ok_records if r.has_opengraph is not None]
    known_lang = [r for r in ok_records if r.has_html_lang is not None]

    llms_cnt = sum(1 for r in known_llms if r.has_llms_txt is True)
    ucp_cnt = sum(1 for r in known_ucp if r.has_ucp is True)
    schema_cnt = sum(1 for r in ok_records if r.has_entity_schema is True)
    og_cnt = sum(1 for r in known_og if r.has_opengraph is True)
    lang_cnt = sum(1 for r in known_lang if r.has_html_lang is True)

    finding_counts: Counter[str] = Counter()
    for r in ok_records:
        for code in r.top_finding_codes:
            if code != "LLMS_TXT_MISSING":
                finding_counts[code] += 1

    top_10 = sorted(
        ok_records,
        key=lambda r: (
            int(r.overall_score or 0),
            int(r.has_llms_txt or 0),
            r.hreflang_count,
        ),
        reverse=True,
    )[:10]

    return {
        "total_targets": total,
        "ok_count": len(ok_records),
        "blocked_count": len(blocked_records),
        "robots_disallowed_count": len(robots_disallowed_records),
        "error_count": len(error_records),
        "mean_score": mean_score,
        "median_score": median_score,
        "search_bot_block_pct": round((search_blocked_cnt / total) * 100.0, 1) if total else 0.0,
        "training_bot_block_pct": round((training_blocked_cnt / total) * 100.0, 1) if total else 0.0,
        "llms_txt_pct": round((llms_cnt / len(known_llms)) * 100.0, 1) if known_llms else 0.0,
        "ucp_pct": round((ucp_cnt / len(known_ucp)) * 100.0, 1) if known_ucp else 0.0,
        "entity_schema_pct": round((schema_cnt / len(ok_records)) * 100.0, 1) if ok_records else 0.0,
        "opengraph_pct": round((og_cnt / len(known_og)) * 100.0, 1) if known_og else 0.0,
        "html_lang_pct": round((lang_cnt / len(known_lang)) * 100.0, 1) if known_lang else 0.0,
        "cohort_stats": cohort_stats,
        "top_findings": [
            {"code": c, "count": n} for c, n in finding_counts.most_common(8)
        ],
        "top_10": [
            {
                "name": r.name,
                "domain": r.domain,
                "cohort": r.cohort,
                "score": r.overall_score,
                "grade": r.grade,
                "has_llms_txt": bool(r.has_llms_txt),
                "has_entity_schema": bool(r.has_entity_schema),
            }
            for r in top_10
        ],
    }
