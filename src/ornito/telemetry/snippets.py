"""Zero-latency 3-line telemetry snippet generator for Next.js Middleware and Cloudflare Workers."""
from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

TelemetryTarget = Literal["nextjs", "cloudflare"]


class TelemetrySnippetBundle(BaseModel):
    target: TelemetryTarget
    domain: str
    endpoint: str
    filename: str
    language: str
    code: str
    install_steps: list[str] = Field(default_factory=list)


def _normalize_domain(domain: str) -> str:
    raw = domain.strip().lower()
    if "://" in raw:
        raw = urlparse(raw).hostname or raw
    return raw.split("/")[0].removeprefix("www.") or "example.com"


def generate_telemetry_snippet(
    domain: str,
    *,
    target: TelemetryTarget,
    endpoint: str = "https://api.ornitorank.me/api/telemetry/ingest",
    include_referrals: bool = True,
) -> TelemetrySnippetBundle:
    """Generate a non-blocking, privacy-safe (no IP/cookies) AI bot & referral telemetry hook."""
    clean_dom = _normalize_domain(domain)
    clean_ep = endpoint.strip() or "https://api.ornitorank.me/api/telemetry/ingest"

    if target == "nextjs":
        ref_decl = (
            'const AI_REF_RE = /(chatgpt\\.com|chat\\.openai\\.com|perplexity\\.ai|claude\\.ai|gemini\\.google\\.com|copilot\\.microsoft\\.com|grok\\.com|deepseek\\.com|phind\\.com)/i;\n'
            'const AI_UTM_RE = /(chatgpt|perplexity|claude|gemini|copilot|grok|deepseek)/i;\n'
            if include_referrals
            else ""
        )
        ref_logic = (
            '  const rawRef = req.headers.get("referer") || "";\n'
            '  let refererHost = "";\n'
            '  try { refererHost = rawRef ? new URL(rawRef).hostname.replace(/^www\\./, "") : ""; } catch {}\n'
            '  const utmSource = req.nextUrl.searchParams.get("utm_source") || "";\n'
            '  const isAiRef = (refererHost && AI_REF_RE.test(refererHost)) || (utmSource && AI_UTM_RE.test(utmSource));\n'
            '  if (AI_BOT_RE.test(ua) || isAiRef) {\n'
            '    event.waitUntil(\n'
            f'      fetch("{clean_ep}", {{\n'
            '        method: "POST",\n'
            '        headers: { "content-type": "application/json" },\n'
            f'        body: JSON.stringify({{ domain: "{clean_dom}", path: req.nextUrl.pathname, status_code: 200, user_agent: ua, referer: refererHost, utm_source: isAiRef ? utmSource : "" }}),\n'
            '      }).catch(() => {})\n'
            '    );\n'
            '  }\n'
            if include_referrals
            else '  if (AI_BOT_RE.test(ua)) {\n'
            '    event.waitUntil(\n'
            f'      fetch("{clean_ep}", {{\n'
            '        method: "POST",\n'
            '        headers: { "content-type": "application/json" },\n'
            f'        body: JSON.stringify({{ domain: "{clean_dom}", path: req.nextUrl.pathname, status_code: 200, user_agent: ua }}),\n'
            '      }).catch(() => {})\n'
            '    );\n'
            '  }\n'
        )
        code = (
            'import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";\n\n'
            'const AI_BOT_RE = /(OAI-SearchBot|ChatGPT-User|GPTBot|PerplexityBot|Perplexity-User|Claude-SearchBot|Claude-User|ClaudeBot|Google-Extended|Googlebot|Applebot-Extended)/i;\n'
            f"{ref_decl}\n"
            "export function middleware(req: NextRequest, event: NextFetchEvent) {\n"
            '  const ua = req.headers.get("user-agent") || "";\n'
            f"{ref_logic}"
            "  return NextResponse.next();\n"
            "}\n"
        )
        return TelemetrySnippetBundle(
            target="nextjs",
            domain=clean_dom,
            endpoint=clean_ep,
            filename="src/middleware.ts",
            language="typescript",
            code=code,
            install_steps=[
                "1. Add `src/middleware.ts` to your Next.js App Router project (never logs IPs, cookies, or query secrets).",
                "2. `event.waitUntil(...)` sends AI bot & human AI referral telemetry asynchronously with 0ms impact.",
                f"3. Inspect live crawler hits and AI search referrals at `GET /api/telemetry/{clean_dom}`.",
            ],
        )

    if target == "cloudflare":
        ref_decl_cf = (
            'const AI_REF_RE = /(chatgpt\\.com|chat\\.openai\\.com|perplexity\\.ai|claude\\.ai|gemini\\.google\\.com|copilot\\.microsoft\\.com|grok\\.com|deepseek\\.com|phind\\.com)/i;\n'
            'const AI_UTM_RE = /(chatgpt|perplexity|claude|gemini|copilot|grok|deepseek)/i;\n'
            if include_referrals
            else ""
        )
        ref_logic_cf = (
            '    const rawRef = request.headers.get("referer") || "";\n'
            '    let refererHost = "";\n'
            '    try { refererHost = rawRef ? new URL(rawRef).hostname.replace(/^www\\./, "") : ""; } catch {}\n'
            '    const reqUrl = new URL(request.url);\n'
            '    const utmSource = reqUrl.searchParams.get("utm_source") || "";\n'
            '    const isAiRef = (refererHost && AI_REF_RE.test(refererHost)) || (utmSource && AI_UTM_RE.test(utmSource));\n'
            '    if (AI_BOT_RE.test(ua) || isAiRef) {\n'
            '      const path = reqUrl.pathname;\n'
            '      ctx.waitUntil(\n'
            f'        fetch("{clean_ep}", {{\n'
            '          method: "POST",\n'
            '          headers: { "content-type": "application/json" },\n'
            f'          body: JSON.stringify({{ domain: "{clean_dom}", path, status_code: response.status, user_agent: ua, referer: refererHost, utm_source: isAiRef ? utmSource : "" }}),\n'
            '        }).catch(() => {})\n'
            '      );\n'
            '    }\n'
            if include_referrals
            else '    if (AI_BOT_RE.test(ua)) {\n'
            '      const path = new URL(request.url).pathname;\n'
            '      ctx.waitUntil(\n'
            f'        fetch("{clean_ep}", {{\n'
            '          method: "POST",\n'
            '          headers: { "content-type": "application/json" },\n'
            f'          body: JSON.stringify({{ domain: "{clean_dom}", path, status_code: response.status, user_agent: ua }}),\n'
            '        }).catch(() => {})\n'
            '      );\n'
            '    }\n'
        )
        code = (
            'const AI_BOT_RE = /(OAI-SearchBot|ChatGPT-User|GPTBot|PerplexityBot|Perplexity-User|Claude-SearchBot|Claude-User|ClaudeBot|Google-Extended|Googlebot|Applebot-Extended)/i;\n'
            f"{ref_decl_cf}\n"
            "export default {\n"
            "  async fetch(request: Request, _env: unknown, ctx: ExecutionContext): Promise<Response> {\n"
            "    const response = await fetch(request);\n"
            '    const ua = request.headers.get("user-agent") || "";\n'
            f"{ref_logic_cf}"
            "    return response;\n"
            "  },\n"
            "};\n"
        )
        return TelemetrySnippetBundle(
            target="cloudflare",
            domain=clean_dom,
            endpoint=clean_ep,
            filename="ornito-ai-bot-worker.ts",
            language="typescript",
            code=code,
            install_steps=[
                "1. Deploy `ornito-ai-bot-worker.ts` as a Cloudflare Worker route in front of your zone.",
                "2. Logs real origin status codes (`response.status`) to catch `403`/`429` blocks AND human AI search referrals.",
                f"3. Review bot crawl breakdown and AI referral conversions at `GET /api/telemetry/{clean_dom}`.",
            ],
        )

    raise ValueError(f"Unsupported telemetry target: {target}")
