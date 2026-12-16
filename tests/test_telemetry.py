"""TDD tests for AI Bot telemetry classification, snippet generation, CLI, and MCP."""
from __future__ import annotations

import json
from pathlib import Path

from ornito.cli import main as cli_main
from ornito.mcp_server import handle_request
from ornito.telemetry import classify_ai_referral, classify_bot, generate_telemetry_snippet


def test_classify_bot_search_user_fetcher_training_and_browser():
    oai = classify_bot("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0")
    assert oai.is_ai_bot is True
    assert oai.bot_name == "OAI-SearchBot"
    assert oai.category == "search"

    pplx = classify_bot("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0)")
    assert pplx.is_ai_bot is True
    assert pplx.category == "search"

    fetcher = classify_bot("Mozilla/5.0 AppleWebKit/537.36; compatible; ChatGPT-User/1.0")
    assert fetcher.is_ai_bot is True
    assert fetcher.category == "user_fetcher"

    gptbot = classify_bot("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2)")
    assert gptbot.is_ai_bot is True
    assert gptbot.category == "training"

    human = classify_bot("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36")
    assert human.is_ai_bot is False
    assert human.category == "unknown"


def test_generate_telemetry_snippets_privacy_and_waituntil():
    nx = generate_telemetry_snippet("https://www.linear.app/pricing", target="nextjs")
    assert nx.domain == "linear.app"
    assert nx.filename == "src/middleware.ts"
    assert "event.waitUntil(" in nx.code
    assert "OAI-SearchBot" in nx.code
    assert "x-forwarded-for" not in nx.code.lower()

    cf = generate_telemetry_snippet("gymshark.com", target="cloudflare")
    assert cf.domain == "gymshark.com"
    assert cf.filename == "ornito-ai-bot-worker.ts"
    assert "ctx.waitUntil(" in cf.code
    assert "response.status" in cf.code


def test_cli_telemetry_and_mcp_tool(tmp_path: Path, capsys):
    out_file = tmp_path / "middleware.ts"
    rc = cli_main(["telemetry", "snippet", "stripe.com", "--target", "nextjs", "--out", str(out_file), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["domain"] == "stripe.com"
    assert out_file.exists()

    rc2 = cli_main(["telemetry", "classify", "Claude-SearchBot/1.0", "--json"])
    assert rc2 == 0
    cls_payload = json.loads(capsys.readouterr().out)
    assert cls_payload["bot_name"] == "Claude-SearchBot"
    assert cls_payload["category"] == "search"

    mcp_resp = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 77,
            "method": "tools/call",
            "params": {
                "name": "ornito_telemetry_snippet",
                "arguments": {"domain": "posthog.com", "target": "cloudflare"},
            },
        }
    )
    assert mcp_resp is not None
    mcp_data = json.loads(mcp_resp["result"]["content"][0]["text"])
    assert mcp_data["target"] == "cloudflare"
    assert mcp_data["domain"] == "posthog.com"
    assert "chatgpt" in mcp_data["code"].lower()


def test_classify_ai_referral_and_snippet_privacy(capsys):
    ref_gpt = classify_ai_referral("https://chatgpt.com/c/secret-thread-99?token=abc")
    assert ref_gpt.is_ai_referral is True
    assert ref_gpt.source_name == "ChatGPT"
    assert ref_gpt.vendor == "OpenAI"
    assert ref_gpt.referer_host == "chatgpt.com"
    assert ref_gpt.matched_via == "referer"

    ref_pplx = classify_ai_referral("https://www.perplexity.ai/search?q=private-query")
    assert ref_pplx.is_ai_referral is True
    assert ref_pplx.source_name == "Perplexity"
    assert ref_pplx.referer_host == "perplexity.ai"

    ref_utm = classify_ai_referral("https://google.com/", url="https://acme.example/pricing?utm_source=chatgpt.com")
    assert ref_utm.is_ai_referral is True
    assert ref_utm.source_name == "ChatGPT"
    assert ref_utm.matched_via == "utm_source"

    ref_org = classify_ai_referral("https://www.google.com/search?q=acme")
    assert ref_org.is_ai_referral is False
    assert ref_org.matched_via == "none"

    nx_with_ref = generate_telemetry_snippet("acme.example", target="nextjs")
    assert "AI_REF_RE" in nx_with_ref.code
    assert "refererHost" in nx_with_ref.code
    assert "x-forwarded-for" not in nx_with_ref.code.lower()

    nx_bot_only = generate_telemetry_snippet("acme.example", target="nextjs", include_referrals=False)
    assert "AI_REF_RE" not in nx_bot_only.code

    rc = cli_main(["telemetry", "referral", "https://claude.ai/chat/123", "--json"])
    assert rc == 0
    cli_ref = json.loads(capsys.readouterr().out)
    assert cli_ref["is_ai_referral"] is True
    assert cli_ref["source_name"] == "Claude"
