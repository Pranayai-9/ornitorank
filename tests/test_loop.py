"""Tests for Self-Driving SEO + GEO Loop (Find -> Rolling Draft -> Approve -> 14-Day Watch)."""
from __future__ import annotations

import json
from pathlib import Path

from ornito.audit.unified import audit_bundle
from ornito.loop import (
    FORBIDDEN_ACTIONS,
    Opportunity,
    approve_draft,
    build_rolling_draft,
    evaluate_watch,
    find_opportunities,
    load_gsc_rows,
    register_watch,
)


def test_gsc_csv_and_json_loader(tmp_path: Path):
    csv_path = tmp_path / "gsc.csv"
    csv_path.write_text(
        "page,query,clicks,impressions,ctr,position\n"
        "https://acmecloud.example/features,workflow automation tool,18,620,0.029,7.4\n"
        "https://acmecloud.example/,acmecloud pricing,90,400,0.225,1.3\n",
        encoding="utf-8",
    )
    rows_csv = load_gsc_rows(csv_path)
    assert len(rows_csv) == 2
    assert rows_csv[0].page == "https://acmecloud.example/features"
    assert rows_csv[0].position == 7.4

    json_path = tmp_path / "gsc.json"
    json_path.write_text(
        json.dumps([
            {"page": "https://acmecloud.example/vs/alpha", "query": "alphaops alternative", "clicks": 12, "impressions": 450, "ctr": 0.026, "position": 9.2}
        ]),
        encoding="utf-8",
    )
    rows_json = load_gsc_rows(json_path)
    assert len(rows_json) == 1
    assert rows_json[0].impressions == 450


def test_finder_filters_brand_queries_and_merges_audit_and_citation_gaps(tmp_path: Path):
    csv_path = tmp_path / "gsc.csv"
    csv_path.write_text(
        "page,query,clicks,impressions,ctr,position\n"
        "https://acmecloud.example/features,workflow automation tool,18,620,0.029,7.4\n"
        "https://acmecloud.example/,acmecloud login,120,800,0.15,1.2\n"
        "https://acmecloud.example/old,obscure term,1,10,0.1,11.0\n"
        "https://acmecloud.example/deep,enterprise bpm,0,500,0.0,28.0\n",
        encoding="utf-8",
    )
    gsc_rows = load_gsc_rows(csv_path)

    audit_rep = audit_bundle(
        "https://acmecloud.example/features",
        "<html><head><title>Features</title></head><body><h1>Features</h1></body></html>",
        robots_txt="User-agent: *\nAllow: /",
    )
    vis_summary = {
        "citation_gaps": [
            {
                "market": "US",
                "engine": "perplexity_sonar",
                "prompt": "Best workflow automation alternatives",
                "competitors_shown": ["AlphaOps"],
                "cited_domains": ["g2.com", "reddit.com"],
            }
        ]
    }
    drift_findings = [
        {"rule_id": "GTIN_REMOVED", "severity": "ERROR", "url": "https://acmecloud.example/features", "message": "GTIN removed"}
    ]

    opps = find_opportunities(
        gsc_rows,
        brand_terms=["acmecloud"],
        audit_reports=[audit_rep],
        visibility_summary=vis_summary,
        drift_findings=drift_findings,
    )
    sources = {o.source for o in opps}
    assert "gsc_striking_distance" in sources
    assert "audit_finding" in sources
    assert "citation_gap" in sources
    assert "schema_drift" in sources
    assert not any("acmecloud login" in o.title.lower() for o in opps)
    assert not any("obscure term" in o.title.lower() for o in opps)
    assert not any("enterprise bpm" in o.title.lower() for o in opps)


def test_drafter_consolidates_into_single_rolling_draft_and_blocks_forbidden_actions(tmp_path: Path):
    opps = [
        Opportunity(
            id="opp-1",
            source="gsc_striking_distance",
            target_url="https://acmecloud.example/features",
            action="update_title_meta",
            title="Align title/meta for 'workflow automation tool' (pos 7.4, 620 imp)",
            priority_score=88.0,
            payload={"query": "workflow automation tool"},
        ),
        Opportunity(
            id="opp-2",
            source="audit_finding",
            target_url="https://acmecloud.example/robots.txt",
            action="modify_robots_disallow",
            title="Block crawler in robots.txt",
            priority_score=95.0,
            payload={},
        ),
        Opportunity(
            id="opp-3",
            source="audit_finding",
            target_url="https://acmecloud.example/legacy",
            action="delete_page",
            title="Remove old page",
            priority_score=70.0,
            payload={},
        ),
        Opportunity(
            id="opp-4",
            source="audit_finding",
            target_url="https://acmecloud.example/p/1",
            action="fabricate_gtin",
            title="Guess missing GTIN",
            priority_score=60.0,
            payload={},
        ),
    ]
    assert "modify_robots_disallow" in FORBIDDEN_ACTIONS
    assert "delete_page" in FORBIDDEN_ACTIONS
    assert "fabricate_gtin" in FORBIDDEN_ACTIONS

    out_dir = tmp_path / "drafts"
    draft = build_rolling_draft(opps, draft_id="weekly-2026-w50", out_dir=out_dir)

    assert draft.status == "PENDING"
    assert len(draft.auto_patches) == 1
    assert draft.auto_patches[0].action == "update_title_meta"
    assert len(draft.manual_review_items) == 3
    assert {m.action for m in draft.manual_review_items} == {
        "modify_robots_disallow",
        "delete_page",
        "fabricate_gtin",
    }

    json_file = out_dir / "weekly-2026-w50.json"
    md_file = out_dir / "weekly-2026-w50.md"
    assert json_file.exists()
    assert md_file.exists()

    approved = approve_draft(json_file, approver="founder")
    assert approved.status == "APPROVED"
    assert approved.approved_by == "founder"


def test_watcher_14_day_verdicts_and_noise_guard(tmp_path: Path):
    db_path = tmp_path / "loop.db"
    wid = register_watch(
        db_path,
        draft_id="weekly-2026-w50",
        url="https://acmecloud.example/features",
        baseline_clicks=100,
        baseline_impressions=1000,
        expected_schema_types=["softwareapplication"],
        watch_days=14,
    )

    healthy = evaluate_watch(
        db_path,
        watch_id=wid,
        http_status=200,
        current_schema_types=["softwareapplication", "faqpage"],
        current_clicks=112,
        current_impressions=1100,
        days_elapsed=7,
    )
    assert healthy.verdict == "WATCHING"

    finished = evaluate_watch(
        db_path,
        watch_id=wid,
        http_status=200,
        current_schema_types=["softwareapplication"],
        current_clicks=125,
        current_impressions=1200,
        days_elapsed=14,
    )
    assert finished.verdict == "HEALTHY"

    bad_http = evaluate_watch(
        db_path,
        watch_id=wid,
        http_status=500,
        current_schema_types=["softwareapplication"],
        current_clicks=100,
        current_impressions=1000,
        days_elapsed=4,
    )
    assert bad_http.verdict == "ROLLBACK_RECOMMENDED"

    schema_gone = evaluate_watch(
        db_path,
        watch_id=wid,
        http_status=200,
        current_schema_types=[],
        current_clicks=100,
        current_impressions=1000,
        days_elapsed=4,
    )
    assert schema_gone.verdict == "ROLLBACK_RECOMMENDED"

    traffic_drop = evaluate_watch(
        db_path,
        watch_id=wid,
        http_status=200,
        current_schema_types=["softwareapplication"],
        current_clicks=60,
        current_impressions=1000,
        days_elapsed=5,
    )
    assert traffic_drop.verdict == "ROLLBACK_RECOMMENDED"

    # Low-baseline noise guard: baseline_clicks < 20 should NOT false-alarm on click percentage drop
    low_wid = register_watch(
        db_path,
        draft_id="weekly-2026-w50",
        url="https://acmecloud.example/new-page",
        baseline_clicks=8,
        baseline_impressions=120,
        expected_schema_types=["softwareapplication"],
    )
    low_eval = evaluate_watch(
        db_path,
        watch_id=low_wid,
        http_status=200,
        current_schema_types=["softwareapplication"],
        current_clicks=4,
        current_impressions=130,
        days_elapsed=5,
    )
    assert low_eval.verdict != "ROLLBACK_RECOMMENDED"
