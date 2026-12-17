# Changelog

All notable changes to `ornitorank` are documented in this file.

## [0.2.1] - 2026-12-17

### Added
- **GitHub Action Auto PR Scorecards (`action.yml`):** Added `comment-on-pr: true` (via `actions/github-script@v7`) to automatically post and update idempotent AI Search CI Gate scorecards on Pull Requests (`<!-- ornitorank-pr-gate -->`), plus `grade` and `passed` action outputs and purple `shield` Marketplace branding.
- **PR Scorecard CLI Renderer (`ornito audit --pr-comment`):** Added `render_pr_comment()` in `ornito.reports.renderer` to emit clean PR scorecard Markdown with bot matrix, top findings, and 1-liner fix commands.

## [0.2.0] - 2026-12-15

### Added
- **Framework-Specific 1-Click Fixers (`ornito.fixers` & `ornito fix --framework`):** Generates multi-file, zero-hallucination GEO & JSON-LD bundles for `nextjs` (App Router TSX + `robots.ts` + `public/llms.txt`), `shopify` (conditional Liquid snippets using real catalog bindings), `wordpress` (`mu-plugins` PHP + WooCommerce support), and `ikas`. Added `ornito_compile_framework_fix` MCP tool.
- **Privacy-Safe AI Bot Telemetry (`ornito.telemetry` & `ornito telemetry`):** Deterministic User-Agent classifier (`OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, `ChatGPT-User`, `GPTBot`, `Google-Extended`) plus 0ms `waitUntil` edge hook generators for Next.js Edge Middleware and Cloudflare Workers. Added `ornito_telemetry_snippet` MCP tool (9 MCP tools total).
- **Resumable Ethical Benchmark & Prospector (`ornito prospect`, `--checkpoint`):** Strict `robots.txt` (`OrnitoBot`) respect and JSONL checkpointing enabling multi-wave 750 -> 5,000+ brand benchmarks.

## [0.1.0] - 2026-12-15

### Added
- **Technical AI Search & GEO Readiness Auditor (`ornito audit`):** Evaluates `OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, and `Googlebot` separately from training crawlers (`GPTBot`, `ClaudeBot`, `Google-Extended`), plus `noindex`/`nosnippet`, `hreflang`, entity JSON-LD, sitemap freshness, and advisory `/llms.txt`.
- **Deterministic 6-Layer E-Commerce Catalog Compiler (`ornito fix`):** Extracts HTML, JSON-LD, Microdata, OpenGraph, embedded JS (`__NEXT_DATA__`, `productDetailModel`, `ShopifyAnalytics`), Shopify/WooCommerce backend JSON, and `/.well-known/ucp` profiles; compiles zero-hallucination `Product` / `ProductGroup` JSON-LD and CSV patches with GTIN check-digit validation.
- **Multi-Engine AI Visibility, SOMV & Citation Gap Tracker (`ornito visibility`):** Supports `$0` offline JSON import and BYOK engines with SQLite historical drift tracking.
- **Self-Driving SEO + GEO Growth Loop (`ornito loop`):** `find` -> single `draft` with safety guardrails -> `approve` -> 14-day `watch` with rollback alerts.
- **Developer Tooling:** `ornito-mcp` stdio MCP server (6 tools), `action.yml` GitHub Action CI gate (`--fail-under`), SVG score badge generator (`ornito badge`), HTML/Markdown reports, and 3 Agent Skills (`skills/`).
- **Global Benchmark Engine (`ornito benchmark`):** Reproducible benchmark suite plus initial 60-brand *State of AI Search Readiness 2026* open dataset.
