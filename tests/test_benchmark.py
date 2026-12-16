"""Tests for reproducible global AI Search Readiness benchmark engine."""
from __future__ import annotations

import json
from pathlib import Path

from ornito.benchmark import (
    BENCHMARK_TARGETS,
    BenchmarkRecord,
    run_benchmark,
    summarize_benchmark,
    write_benchmark_artifacts,
)
from ornito.cli import main as cli_main


def test_benchmark_targets_has_60_brands_across_cohorts():
    assert len(BENCHMARK_TARGETS) == 60
    cohorts = {t["cohort"] for t in BENCHMARK_TARGETS}
    assert cohorts == {"saas", "ai", "ecommerce"}
    domains = [t["domain"] for t in BENCHMARK_TARGETS]
    assert len(set(domains)) == 60


def test_run_benchmark_and_summarize_excludes_waf_from_mean():
    targets = [
        {"domain": "good.example", "name": "GoodCorp", "cohort": "saas"},
        {"domain": "blocked.example", "name": "BlockedCorp", "cohort": "ecommerce"},
    ]

    def fake_fetcher(target: dict[str, str], timeout: int = 12) -> BenchmarkRecord:
        if target["domain"] == "good.example":
            return BenchmarkRecord(
                domain="good.example",
                name="GoodCorp",
                cohort="saas",
                status="ok",
                http_status=200,
                overall_score=92,
                grade="A",
                geo_score=92,
                search_bots_blocked=[],
                training_bots_blocked=["GPTBot"],
                has_entity_schema=True,
                schema_types=["softwareapplication"],
                has_llms_txt=True,
                sitemap_fresh=True,
                has_ucp=False,
                hreflang_count=2,
                top_finding_codes=[],
                audited_at="2026-12-15T00:00:00Z",
            )
        return BenchmarkRecord(
            domain="blocked.example",
            name="BlockedCorp",
            cohort="ecommerce",
            status="blocked_waf",
            http_status=403,
            search_bots_blocked=["OAI-SearchBot"],
            training_bots_blocked=["GPTBot"],
            error="HTTP 403",
            audited_at="2026-12-15T00:00:00Z",
        )

    records = run_benchmark(targets, max_workers=2, fetcher_fn=fake_fetcher)
    assert len(records) == 2

    summary = summarize_benchmark(records)
    assert summary["total_targets"] == 2
    assert summary["ok_count"] == 1
    assert summary["blocked_count"] == 1
    # Must NOT average blocked sites as 0!
    assert summary["mean_score"] == 92.0
    assert summary["median_score"] == 92.0
    assert summary["training_bot_block_pct"] == 100.0
    assert summary["search_bot_block_pct"] == 50.0
    assert summary["llms_txt_pct"] == 100.0


def test_write_benchmark_artifacts_and_cli(tmp_path: Path, monkeypatch):
    def fake_audit(target: dict[str, str], timeout: int = 12) -> BenchmarkRecord:
        return BenchmarkRecord(
            domain=target["domain"],
            name=target["name"],
            cohort=target["cohort"],
            status="ok",
            http_status=200,
            overall_score=85,
            grade="B",
            geo_score=85,
            has_entity_schema=True,
            schema_types=["organization"],
            has_llms_txt=False,
            audited_at="2026-12-15T00:00:00Z",
        )

    import ornito.benchmark.runner as runner_mod

    monkeypatch.setattr(runner_mod, "audit_single_target", fake_audit)
    out_dir = tmp_path / "bench"
    rc = cli_main(["benchmark", "--cohort", "ai", "--limit", "3", "--workers", "2", "--out-dir", str(out_dir)])
    assert rc == 0

    dataset = json.loads((out_dir / "dataset.json").read_text(encoding="utf-8"))
    assert dataset["summary"]["total_targets"] == 3
    assert (out_dir / "dataset.csv").exists()
    report_md = (out_dir / "REPORT.md").read_text(encoding="utf-8")
    assert "State of AI Search Readiness 2026" in report_md


def test_run_benchmark_resumable_uses_checkpoint_and_skips_completed(tmp_path: Path):
    from ornito.benchmark.runner import run_benchmark_resumable

    ckpt = tmp_path / "checkpoint.jsonl"
    existing = BenchmarkRecord(
        domain="one.example",
        name="One",
        cohort="saas",
        status="ok",
        http_status=200,
        overall_score=95,
        grade="A",
        geo_score=95,
        has_entity_schema=True,
        has_llms_txt=True,
        audited_at="2026-12-15T00:00:00Z",
    )
    ckpt.write_text(existing.model_dump_json() + "\n", encoding="utf-8")

    called: list[str] = []

    def fake_fetcher(target: dict[str, str], timeout: int = 12) -> BenchmarkRecord:
        called.append(target["domain"])
        return BenchmarkRecord(
            domain=target["domain"],
            name=target["name"],
            cohort=target["cohort"],
            status="robots_disallowed",
            error="Disallowed by robots.txt",
            audited_at="2026-12-15T00:00:00Z",
        )

    targets = [
        {"domain": "one.example", "name": "One", "cohort": "saas"},
        {"domain": "two.example", "name": "Two", "cohort": "ai"},
    ]
    records = run_benchmark_resumable(
        targets,
        ckpt,
        max_workers=1,
        delay_seconds=0.0,
        fetcher_fn=fake_fetcher,
    )
    assert called == ["two.example"]
    assert len(records) == 2
    assert records[0].overall_score == 95
    assert records[1].status == "robots_disallowed"

    summary = summarize_benchmark(records)
    assert summary["robots_disallowed_count"] == 1
    assert summary["mean_score"] == 95.0
