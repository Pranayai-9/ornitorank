---
name: ornito-telemetry
description: Add privacy-safe, 0ms Edge Middleware (Next.js) or Cloudflare Worker AI bot telemetry hooks to track real OAI-SearchBot, PerplexityBot, and GPTBot hits and catch 403/429 WAF blocks.
---

# OrnitoRank AI Bot Edge Telemetry

Use this skill when a site owner wants real server/edge visibility into which AI crawlers visit which routes — and whether edge WAFs return `403`/`429` blocks.

## Quick Commands

```bash
# Generate Next.js App Router Edge Middleware
ornito telemetry snippet https://your-site.example --target nextjs --out src/middleware.ts

# Generate Cloudflare Worker hook (logs real response.status)
ornito telemetry snippet https://your-site.example --target cloudflare --out ornito-ai-bot-worker.ts

# Classify any HTTP User-Agent deterministically
ornito telemetry classify "Mozilla/5.0 AppleWebKit/537.36; compatible; OAI-SearchBot/1.0"
```

## MCP Tool

- `ornito_telemetry_snippet(domain, target="nextjs"|"cloudflare", endpoint?)`

## Privacy & Latency Contract

1. **Zero IP or Cookie Storage:** Snippets only forward `domain`, stripped pathname, HTTP status, and crawler `user_agent`. Query strings are stripped server-side.
2. **Non-Blocking:** Always runs inside `event.waitUntil` / `ctx.waitUntil` so human page loads incur `0ms` added latency.
