"""Tests for OrnitoRank Developer CLI and Stdio MCP Server."""
from __future__ import annotations

import json
from pathlib import Path

from ornito.cli import main as cli_main
from ornito.mcp_server import handle_request


def test_cli_audit_ci_gate_and_outputs(tmp_path: Path, capsys):
    html_file = tmp_path / "product.html"
    html_file.write_text(
        """<!doctype html>
<html>
<head>
  <title>Widget</title>
  <script src="https://cdn.shopify.com/s/files/1/theme.js"></script>
  <script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Widget"}</script>
</head>
<body><h1>Widget</h1><p>Free shipping over $50. 30-day returns.</p></body>
</html>""",
        encoding="utf-8",
    )
    md_out = tmp_path / "report.md"
    html_out = tmp_path / "report.html"
    badge_out = tmp_path / "badge.svg"

    rc_fail = cli_main(
        [
            "audit",
            str(html_file),
            "--fail-under",
            "99",
            "--markdown",
            str(md_out),
            "--html",
            str(html_out),
            "--badge",
            str(badge_out),
            "--json",
        ]
    )
    assert rc_fail == 2
    out_json = json.loads(capsys.readouterr().out)
    assert "overall_score" in out_json
    assert md_out.exists()
    assert html_out.exists()
    assert "<svg" in badge_out.read_text(encoding="utf-8")

    rc_pass = cli_main(["audit", str(html_file), "--fail-under", "10", "--json"])
    assert rc_pass == 0
    capsys.readouterr()


def test_cli_badge_and_loop_and_visibility_flow(tmp_path: Path, capsys):
    rc_badge = cli_main(["badge", "88"])
    assert rc_badge == 0
    assert "<svg" in capsys.readouterr().out

    gsc_csv = tmp_path / "gsc.csv"
    gsc_csv.write_text(
        "page,query,clicks,impressions,ctr,position\n"
        "https://acmecloud.example/features,workflow automation tool,18,620,0.029,7.4\n",
        encoding="utf-8",
    )
    opps_json = tmp_path / "opps.json"
    drafts_dir = tmp_path / "drafts"

    assert cli_main(["loop", "find", "--gsc", str(gsc_csv), "--brand", "acmecloud", "--out", str(opps_json)]) == 0
    capsys.readouterr()
    assert opps_json.exists()

    assert cli_main(["loop", "draft", "--opportunities", str(opps_json), "--id", "d1", "--out-dir", str(drafts_dir)]) == 0
    capsys.readouterr()
    draft_file = drafts_dir / "d1.json"
    assert draft_file.exists()

    assert cli_main(["loop", "approve", "--draft", str(draft_file), "--by", "tester"]) == 0
    capsys.readouterr()
    approved = json.loads(draft_file.read_text(encoding="utf-8"))
    assert approved["status"] == "APPROVED"

    profile_json = tmp_path / "profile.json"
    profile_json.write_text(
        json.dumps({"name": "AcmeCloud", "domain": "acmecloud.example", "competitors": [{"name": "AlphaOps"}]}),
        encoding="utf-8",
    )
    resp_json = tmp_path / "responses.json"
    resp_json.write_text(
        json.dumps([
            {
                "engine": "gemini_search",
                "model": "gemini-2.5-flash",
                "prompt": "Best workflow tool?",
                "answer_text": "AcmeCloud is recommended at https://acmecloud.example/",
                "citations": ["https://acmecloud.example/"],
            }
        ]),
        encoding="utf-8",
    )
    vis_db = tmp_path / "vis.db"
    assert cli_main(["visibility", "--profile", str(profile_json), "--import", str(resp_json), "--db", str(vis_db), "--json"]) == 0
    vis_out = json.loads(capsys.readouterr().out)
    assert vis_out["summary"]["visibility_rate"] == 100.0


def test_mcp_server_initialize_tools_list_and_calls():
    init_resp = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["protocolVersion"] == "2024-11-05"

    assert handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert list_resp is not None
    tool_names = {t["name"] for t in list_resp["result"]["tools"]}
    assert tool_names == {
        "ornito_audit_html",
        "ornito_audit_url",
        "ornito_compile_fix",
        "ornito_compile_framework_fix",
        "ornito_telemetry_snippet",
        "ornito_analyze_visibility",
        "ornito_loop_find_and_draft",
        "ornito_generate_badge",
        "ornito_prospect_domain",
    }

    badge_call = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "ornito_generate_badge", "arguments": {"score": 91}},
        }
    )
    assert badge_call is not None
    assert "<svg" in badge_call["result"]["content"][0]["text"]

    audit_call = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "ornito_audit_html",
                "arguments": {
                    "url": "https://acmecloud.example/",
                    "html": "<html><head><title>Acme</title></head><body><h1>Acme</h1></body></html>",
                },
            },
        }
    )
    assert audit_call is not None
    parsed = json.loads(audit_call["result"]["content"][0]["text"])
    assert "overall_score" in parsed
