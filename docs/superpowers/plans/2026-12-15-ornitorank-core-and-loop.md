# OrnitoRank Open-Source Engine (`ornitorank` / CLI: `ornito`) — Phase 1 & Phase 2 Plan

**Goal:** Build the global, developer-first open-source SEO + GEO engine (`ornitorank`, CLI command `ornito`) in `C:\codes\ornitorank-oss`.

## Architecture
- `src/ornito/audit/geo_readiness.py`: Technical AI search readiness auditor (Search bots vs Training bots vs User fetchers, `robots.txt` agent precedence, `noindex`/`nosnippet`, `hreflang`, entity schema, advisory `llms.txt`, sitemap freshness).
- `src/ornito/audit/catalog/`: Deterministic 6-layer e-commerce catalog compiler (HTML + JSON-LD + Microdata + Embedded JS + Shopify/WooCommerce backend + UCP), `Compilation Gap` detection, zero-hallucination JSON-LD/CSV compilation, and SQLite schema drift monitoring.
- `src/ornito/audit/unified.py`: Unified `audit_bundle()` and `audit_url()` orchestrating GEO readiness + E-Commerce Catalog Compilation Gap.
- `src/ornito/visibility/`: Multi-engine AI visibility, SOMV, contextual sentiment, and third-party citation gap engine + SQLite drift store.
- `src/ornito/loop/`: Self-Driving SEO + GEO Loop (`gsc_client.py`, `finder.py`, `drafter.py`, `watcher.py`) with hard safety guardrails and 14-day watch / rollback alerts.
- `src/ornito/reports/`: SVG score badge, Markdown PR summary, and self-contained HTML diagnostic report.
- `src/ornito/cli.py` & `src/ornito/mcp_server.py`: `ornito` developer CLI with CI gates and stdio MCP server.
- `skills/`, `action.yml`, `examples/`, `README.md`.

## Tasks
1. Repository scaffold, packaging & plan record
2. Technical AI Search & GEO Readiness Auditor (TDD)
3. Deterministic Catalog Compilation Gap Engine & Unified Auditor (TDD)
4. Multi-Engine AI Visibility, SOMV & Citation Gap (TDD)
5. Self-Driving SEO + GEO Loop (TDD)
6. Developer Reports & SVG Score Badge (TDD)
7. Developer CLI & Stdio MCP Server (TDD)
8. Agent Skills, GitHub Action, Examples & README
9. Final Verification Gate & Security Scan
