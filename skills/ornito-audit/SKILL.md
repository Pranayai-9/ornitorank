---
name: ornito-audit
description: Audit any website or e-commerce product page for AI Search (GEO) readiness and deterministic JSON-LD Compilation Gaps using the ornito CLI or MCP server.
---

# OrnitoRank Technical GEO & Catalog Audit

Use this skill when auditing a site, landing page, or e-commerce product page for Google Search, Google Shopping, and AI Search (ChatGPT Search, Perplexity, Claude Search, Google AI Overviews).

## Quick Commands

```bash
# Audit a live URL (auto-detects SaaS vs. E-Commerce PDP)
ornito audit https://example.com --markdown audit.md --html audit.html --badge badge.svg

# Enforce a CI gate (exits 2 if score < 80)
ornito audit https://shop.example.com/products/widget --fail-under 80

# Compile a zero-hallucination Product/ProductGroup JSON-LD patch
ornito fix https://shop.example.com/products/widget --out fix.jsonld --csv fix.csv
```

## MCP Tools

- `ornito_audit_url` / `ornito_audit_html`: Full GEO + Compilation Gap audit.
- `ornito_compile_fix`: Deterministic JSON-LD compiler.
- `ornito_generate_badge`: SVG AI Readiness score badge.

## Engineering Rules

1. **Search Bots vs. Training Bots:** Blocking `GPTBot` or `Google-Extended` is a policy choice and does NOT break AI Search indexing as long as `OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, and `Googlebot` are allowed.
2. **Zero Hallucination:** Never invent missing `GTIN`/`EAN` or material values (`TRULY_MISSING`). Only compile evidence-backed data observed in HTML, Microdata, embedded JS (`__NEXT_DATA__`, etc.), or backend product JSON.
3. **`llms.txt` is Advisory:** Treat `/llms.txt` as optional developer/agent documentation, never as a mandatory ranking factor.
