"""Tests for polite ornito prospect module, HTML audit card, and personalized drafts."""
from __future__ import annotations

import json
from pathlib import Path

from ornito.benchmark.runner import BenchmarkRecord
from ornito.cli import main as cli_main
from ornito.mcp_server import handle_request
from ornito.prospect import (
    compute_opportunity_score,
    prospect_from_records,
    prospect_targets,
)


def _sample_record(domain: str = "acme-shop.example", score: int = 74) -> BenchmarkRecord:
    return BenchmarkRecord(
        domain=domain,
        name="Acme Shop",
        cohort="ecommerce",
        status="ok",
        http_status=200,
        overall_score=score,
        grade="C",
        geo_score=score,
        has_entity_schema=False,
        has_llms_txt=False,
        has_opengraph=False,
        has_html_lang=True,
        top_finding_codes=[
            "MISSING_ENTITY_SCHEMA",
            "MISSING_OPENGRAPH",
            "LLMS_TXT_MISSING",
        ],
        audited_at="2026-12-15T00:00:00Z",
    )


def test_compute_opportunity_score_prioritizes_fixable_gaps():
    weak = _sample_record(score=74)
    strong = BenchmarkRecord(
        domain="perfect.example",
        name="Perfect",
        cohort="saas",
        status="ok",
        http_status=200,
        overall_score=100,
        grade="A",
        geo_score=100,
        has_entity_schema=True,
        has_llms_txt=True,
        has_opengraph=True,
        has_html_lang=True,
        top_finding_codes=[],
        audited_at="2026-12-15T00:00:00Z",
    )
    disallowed = BenchmarkRecord(
        domain="private.example",
        name="Private",
        cohort="saas",
        status="robots_disallowed",
        error="Disallowed by robots.txt",
        audited_at="2026-12-15T00:00:00Z",
    )
    assert compute_opportunity_score(weak) > 50
    assert compute_opportunity_score(strong) == 0
    assert compute_opportunity_score(disallowed) == 0


def test_prospect_from_records_renders_html_cards_and_draft_messages(tmp_path: Path):
    records = [
        _sample_record("gapstore.example", 74),
        BenchmarkRecord(
            domain="clean.example",
            name="Clean SaaS",
            cohort="saas",
            status="ok",
            http_status=200,
            overall_score=100,
            grade="A",
            has_entity_schema=True,
            has_llms_txt=True,
            has_opengraph=True,
            has_html_lang=True,
            audited_at="2026-12-15T00:00:00Z",
        ),
    ]
    reports_dir = tmp_path / "cards"
    prospects = prospect_from_records(records, reports_dir=reports_dir, locale="en")
    assert len(prospects) == 2
    # Highest opportunity must be ranked first
    top = prospects[0]
    assert top.domain == "gapstore.example"
    assert top.review_status == "DRAFT_DO_NOT_SEND"
    assert "74/100" in top.email_draft
    assert len(top.plain_findings) == 3
    card_path = reports_dir / "gapstore.example.html"
    assert card_path.exists()
    html_card = card_path.read_text(encoding="utf-8")
    assert "OrnitoRank" in html_card
    assert "gapstore.example" in html_card

    # Turkish draft support
    prospects_tr = prospect_from_records([_sample_record("magaza.example", 70)], locale="tr")
    assert "70/100" in prospects_tr[0].email_draft
    assert prospects_tr[0].review_status == "DRAFT_DO_NOT_SEND"


def test_prospect_cli_and_mcp_tool(tmp_path: Path, monkeypatch, capsys):
    def fake_fetcher(target: dict[str, str], timeout: int = 12) -> BenchmarkRecord:
        return _sample_record(target["domain"], 78)

    import ornito.prospect.prospector as prospector_mod

    monkeypatch.setattr(prospector_mod, "audit_single_target", fake_fetcher)

    targets_file = tmp_path / "targets.json"
    targets_file.write_text(
        json.dumps([{"domain": "indieapp.example", "name": "IndieApp", "cohort": "indie_saas"}]),
        encoding="utf-8",
    )
    out_json = tmp_path / "prospects.json"
    cards_dir = tmp_path / "cards"

    rc = cli_main(
        [
            "prospect",
            "--targets",
            str(targets_file),
            "--reports-dir",
            str(cards_dir),
            "--out",
            str(out_json),
            "--json",
        ]
    )
    assert rc == 0
    cli_data = json.loads(capsys.readouterr().out)
    assert len(cli_data) == 1
    assert cli_data[0]["domain"] == "indieapp.example"
    assert (cards_dir / "indieapp.example.html").exists()
    assert out_json.exists()

    # Check prospect_targets helper directly
    direct = prospect_targets(
        [{"domain": "b.example", "name": "B", "cohort": "agency"}],
        fetcher_fn=fake_fetcher,
    )
    assert direct[0].domain == "b.example"

    # Check MCP tool
    resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "ornito_prospect_domain",
                "arguments": {"domain": "indieapp.example", "cohort": "saas", "locale": "en"},
            },
        }
    )
    assert resp is not None
    text = resp["result"]["content"][0]["text"]
    parsed = json.loads(text)
    assert parsed["domain"] == "indieapp.example"
    assert parsed["review_status"] == "DRAFT_DO_NOT_SEND"
