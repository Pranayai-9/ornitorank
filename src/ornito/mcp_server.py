"""Pure-stdlib JSON-RPC 2.0 Stdio MCP Server for OrnitoRank."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ornito import __version__
from ornito.audit.catalog.pipeline import analyze_pdp, fetch_and_analyze_url
from ornito.audit.unified import audit_bundle, audit_url
from ornito.fixers import compile_framework_fix
from ornito.loop.drafter import build_rolling_draft
from ornito.loop.finder import find_opportunities
from ornito.loop.models import GscRow
from ornito.prospect import prospect_targets
from ornito.reports.badge import render_score_badge_svg
from ornito.telemetry import generate_telemetry_snippet
from ornito.visibility.engine import analyze_response, summarize_visibility_run

TOOLS: list[dict[str, Any]] = [
    {
        "name": "ornito_audit_html",
        "description": "Audit raw HTML (+ optional robots.txt, llms.txt, sitemap.xml) for AI Search (GEO) readiness and e-commerce Catalog Compilation Gaps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Canonical page URL"},
                "html": {"type": "string", "description": "Raw HTML content"},
                "robots_txt": {"type": "string"},
                "llms_txt": {"type": "string"},
                "sitemap_xml": {"type": "string"},
                "mode": {"type": "string", "enum": ["auto", "geo", "ecommerce"], "default": "auto"},
            },
            "required": ["url", "html"],
        },
    },
    {
        "name": "ornito_audit_url",
        "description": "Politely fetch a live URL and run unified AI Search (GEO) readiness + E-Commerce Catalog Compilation Gap audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "mode": {"type": "string", "enum": ["auto", "geo", "ecommerce"], "default": "auto"},
                "check_ucp": {"type": "boolean", "default": True},
            },
            "required": ["url"],
        },
    },
    {
        "name": "ornito_compile_fix",
        "description": "Compile a zero-hallucination Product/ProductGroup JSON-LD fix from an e-commerce PDP HTML or live URL.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "html": {"type": "string", "description": "Optional raw HTML; if omitted, fetches url politely."},
            },
            "required": ["url"],
        },
    },
    {
        "name": "ornito_analyze_visibility",
        "description": "Compute AI Search Visibility Rate, Share of Model Voice (SOMV), Sentiment, and Citation Gaps from AI engine responses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand_profile": {"type": "object"},
                "responses": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["brand_profile", "responses"],
        },
    },
    {
        "name": "ornito_loop_find_and_draft",
        "description": "Run Self-Driving SEO + GEO finder on GSC rows and produce a safety-guardrailed rolling draft.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "gsc_rows": {"type": "array", "items": {"type": "object"}},
                "brand_terms": {"type": "array", "items": {"type": "string"}},
                "draft_id": {"type": "string", "default": "mcp-rolling-draft"},
                "out_dir": {"type": "string", "default": ".ornito/drafts"},
            },
            "required": ["gsc_rows", "brand_terms"],
        },
    },
    {
        "name": "ornito_generate_badge",
        "description": "Generate an SVG AI Readiness Score badge for a README or dashboard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "score": {"type": "integer", "minimum": 0, "maximum": 100},
                "label": {"type": "string", "default": "Ornito AI Score"},
            },
            "required": ["score"],
        },
    },
    {
        "name": "ornito_prospect_domain",
        "description": "Politely audit a domain for outreach opportunity score, concrete findings, and DRAFT-only feedback copy.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string"},
                "name": {"type": "string"},
                "cohort": {"type": "string", "default": "saas"},
                "locale": {"type": "string", "enum": ["en", "tr"], "default": "en"},
            },
            "required": ["domain"],
        },
    },
    {
        "name": "ornito_compile_framework_fix",
        "description": "Compile a ready-to-apply multi-file GEO & JSON-LD patch bundle for Next.js, Shopify, WordPress, or ikas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string"},
                "framework": {"type": "string", "enum": ["nextjs", "shopify", "wordpress", "ikas"]},
                "html": {"type": "string", "description": "Optional raw HTML; if omitted, audits live URL politely."},
                "block_training_bots": {"type": "boolean", "default": False},
            },
            "required": ["url", "framework"],
        },
    },
    {
        "name": "ornito_telemetry_snippet",
        "description": "Generate a zero-latency Next.js Edge Middleware or Cloudflare Worker snippet to track AI bot visits and human AI referrals.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string"},
                "target": {"type": "string", "enum": ["nextjs", "cloudflare"], "default": "nextjs"},
                "endpoint": {"type": "string", "default": "https://api.ornitorank.me/api/telemetry/ingest"},
                "include_referrals": {"type": "boolean", "default": True},
            },
            "required": ["domain"],
        },
    },
]


def _call_tool(name: str, args: dict[str, Any]) -> str:
    if name == "ornito_audit_html":
        report = audit_bundle(
            args["url"],
            args["html"],
            robots_txt=args.get("robots_txt"),
            llms_txt=args.get("llms_txt"),
            sitemap_xml=args.get("sitemap_xml"),
            mode=args.get("mode", "auto"),
        )
        return report.model_dump_json(indent=2)

    if name == "ornito_audit_url":
        report = audit_url(
            args["url"],
            mode=args.get("mode", "auto"),
            check_ucp=bool(args.get("check_ucp", True)),
        )
        return report.model_dump_json(indent=2)

    if name == "ornito_compile_fix":
        html_input = args.get("html")
        if html_input:
            pdp = analyze_pdp(html_input, args["url"])
            return pdp.fix.model_dump_json(indent=2)
        res = fetch_and_analyze_url(args["url"])
        return json.dumps(res, indent=2, ensure_ascii=False)

    if name == "ornito_analyze_visibility":
        profile = args["brand_profile"]
        analyzed = [analyze_response(profile, r) for r in args["responses"]]
        summary = summarize_visibility_run(profile, analyzed, source_mode="mcp")
        return json.dumps(summary, indent=2, ensure_ascii=False)

    if name == "ornito_loop_find_and_draft":
        rows = [GscRow.model_validate(r) for r in args["gsc_rows"]]
        opps = find_opportunities(rows, brand_terms=list(args["brand_terms"]))
        draft = build_rolling_draft(
            opps,
            draft_id=str(args.get("draft_id") or "mcp-rolling-draft"),
            out_dir=Path(str(args.get("out_dir") or ".ornito/drafts")),
        )
        return draft.model_dump_json(indent=2)

    if name == "ornito_generate_badge":
        return render_score_badge_svg(
            int(args["score"]),
            label=str(args.get("label") or "Ornito AI Score"),
        )

    if name == "ornito_prospect_domain":
        domain = str(args["domain"]).strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0]
        target = {
            "domain": domain,
            "name": str(args.get("name") or domain),
            "cohort": str(args.get("cohort") or "saas"),
        }
        res = prospect_targets([target], locale=str(args.get("locale") or "en"))
        return res[0].model_dump_json(indent=2)

    if name == "ornito_compile_framework_fix":
        html_input = args.get("html")
        report = (
            audit_bundle(args["url"], html_input, mode="auto")
            if html_input
            else audit_url(args["url"], mode="auto")
        )
        bundle = compile_framework_fix(
            report,
            framework=args["framework"],
            block_training_bots=bool(args.get("block_training_bots", False)),
        )
        return bundle.model_dump_json(indent=2)

    if name == "ornito_telemetry_snippet":
        snip = generate_telemetry_snippet(
            args["domain"],
            target=args.get("target") or "nextjs",
            endpoint=str(args.get("endpoint") or "https://api.ornitorank.me/api/telemetry/ingest"),
            include_referrals=bool(args.get("include_referrals", True)),
        )
        return snip.model_dump_json(indent=2)

    raise ValueError(f"Unknown tool: {name}")


def handle_request(req: dict[str, Any]) -> dict[str, Any] | None:
    """Handle one JSON-RPC 2.0 MCP request; return None for notifications."""
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method.startswith("notifications/"):
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "ornitorank", "version": __version__},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            text_out = _call_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": text_out}]},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            req = json.loads(stripped)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
