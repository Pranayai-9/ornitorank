"""Benchmark dataset & publication-ready REPORT.md writer."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from .runner import BenchmarkRecord, summarize_benchmark


def write_benchmark_artifacts(records: list[BenchmarkRecord], out_dir: Path) -> dict[str, Path]:
    """Write dataset.json, dataset.csv, and REPORT.md into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = summarize_benchmark(records)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    json_path = out_dir / "dataset.json"
    json_path.write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "summary": summary,
                "records": [r.model_dump(mode="json") for r in records],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    csv_path = out_dir / "dataset.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "domain",
                "name",
                "cohort",
                "status",
                "http_status",
                "overall_score",
                "grade",
                "search_bots_blocked",
                "training_bots_blocked",
                "has_entity_schema",
                "has_llms_txt",
                "has_opengraph",
                "has_html_lang",
                "sitemap_fresh",
                "has_ucp",
                "hreflang_count",
                "top_finding_codes",
            ]
        )
        for r in records:
            writer.writerow(
                [
                    r.domain,
                    r.name,
                    r.cohort,
                    r.status,
                    r.http_status or "",
                    r.overall_score if r.overall_score is not None else "",
                    r.grade or "",
                    ";".join(r.search_bots_blocked),
                    ";".join(r.training_bots_blocked),
                    r.has_entity_schema if r.has_entity_schema is not None else "",
                    r.has_llms_txt if r.has_llms_txt is not None else "",
                    r.has_opengraph if r.has_opengraph is not None else "",
                    r.has_html_lang if r.has_html_lang is not None else "",
                    r.sitemap_fresh if r.sitemap_fresh is not None else "",
                    r.has_ucp if r.has_ucp is not None else "",
                    r.hreflang_count,
                    ";".join(r.top_finding_codes),
                ]
            )

    lines = [
        "# State of AI Search Readiness 2026 — Global Benchmark",
        "",
        f"- **Generated:** {generated_at}",
        f"- **Brands Audited:** {summary['total_targets']} (`{summary['ok_count']}` reachable HTTP 200, `{summary['blocked_count']}` WAF-blocked, `{summary.get('robots_disallowed_count', 0)}` robots.txt-disallowed, `{summary['error_count']}` timeout/HTTP error)",
        f"- **Mean AI Readiness Score (reachable sites):** **{summary['mean_score']}/100** (Median: {summary['median_score']}/100)",
        f"- **Search Bots Blocked (`OAI-SearchBot` / `PerplexityBot` / `Claude-SearchBot` / `Googlebot`):** {summary['search_bot_block_pct']}%",
        f"- **Training Bots Blocked (`GPTBot` / `ClaudeBot` / `Google-Extended`):** {summary['training_bot_block_pct']}%",
        f"- **Entity JSON-LD Adoption (reachable):** {summary['entity_schema_pct']}%",
        f"- **`/llms.txt` Adoption:** {summary['llms_txt_pct']}%",
        f"- **Universal Commerce Protocol (`/.well-known/ucp`):** {summary['ucp_pct']}%",
        "",
        "## Cohort Breakdown",
        "",
        "| Cohort | Total | Reachable | Mean Score |",
        "| :--- | :---: | :---: | :---: |",
    ]
    for cohort, st in summary["cohort_stats"].items():
        lines.append(f"| `{cohort}` | {st['total']} | {st['ok_count']} | **{st['mean_score']}/100** |")

    lines.extend(["", "## Top 10 AI-Ready Brands", "", "| # | Brand | Domain | Cohort | Score | Entity Schema | `llms.txt` |", "| :---: | :--- | :--- | :--- | :---: | :---: | :---: |"])
    for idx, row in enumerate(summary["top_10"], start=1):
        lines.append(
            f"| {idx} | {row['name']} | `{row['domain']}` | `{row['cohort']}` | **{row['score']}/100 ({row['grade']})** | {'Yes' if row['has_entity_schema'] else 'No'} | {'Yes' if row['has_llms_txt'] else 'No'} |"
        )

    lines.extend(["", "## Most Common Technical Issues (Excluding Advisory `llms.txt`)", ""])
    if not summary["top_findings"]:
        lines.append("_None_")
    else:
        for item in summary["top_findings"]:
            lines.append(f"- **`{item['code']}`**: observed on {item['count']} reachable brands")

    lines.extend(["", "---", "_Generated reproducibly with `ornito benchmark` — [ornitorank.me](https://ornitorank.me)_"])
    md_path = out_dir / "REPORT.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")

    return {"json": json_path, "csv": csv_path, "markdown": md_path}
