<div align="center">

# OrnitoRank (`ornito`)

**Open-source Lighthouse, Deterministic Fix Compiler & Self-Driving Growth Agent for AI Search (GEO) and SEO.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-Stdio%20Server-10B981)](src/ornito/mcp_server.py)
[![Website](https://img.shields.io/badge/Cloud%20%26%20Live%20Audit-ornitorank.me-16a34a)](https://ornitorank.me)

*Audit AI crawler access, compile zero-hallucination JSON-LD from your actual pages, track multi-engine AI citations, and run a safety-guardrailed 14-day SEO/GEO loop — from your terminal, CI pipeline, or coding agent.*

</div>

---

## Why OrnitoRank?

Most SEO/GEO tools either **dump a passive dashboard** (*"you were mentioned 14% of the time"*) or **hallucinate schema fields**. OrnitoRank ships the full engineering loop:

| Capability | Passive AI Trackers | Static Audit Scripts | **OrnitoRank (`ornito`)** |
| :--- | :---: | :---: | :---: |
| **Search Bot vs. Training Bot Matrix** (`OAI-SearchBot` ≠ `GPTBot`) | Partial | Yes | **Yes** |
| **6-Layer E-Commerce Compilation Gap & Zero-Hallucination JSON-LD** | No | No | **Yes** |
| **Multi-Engine AI Visibility, SOMV & Citation Gaps** | Paid SaaS | No | **Yes (BYOK + $0 Import)** |
| **Self-Driving Loop (Find → 1 Rolling Draft → 14-Day Rollback Watch)** | No | No | **Yes** |
| **CLI + CI Gate (`--fail-under`) + Stdio MCP + Agent Skills** | No | Partial | **Yes** |

---

## Quick Start (30 Seconds)

```bash
pip install ornitorank
# or from source:
pip install -e .
```

### 1. Audit any URL or local HTML file (with CI Gate & SVG Badge)

```bash
# Audit an e-commerce PDP or SaaS landing page
ornito audit examples/sample_product.html --markdown report.md --html report.html --badge badge.svg

# Fail a GitHub PR / deploy if score drops below 80
ornito audit https://ornitorank.me --fail-under 80
```

### 2. Compile a Zero-Hallucination JSON-LD or Framework-Specific Fix

Detects your **Compilation Gaps** (data already visible in HTML, Microdata, `__NEXT_DATA__`, or Shopify/WooCommerce JSON that never made it into `application/ld+json`) and compiles a validated patch—never inventing missing `GTIN`s or fake reviews:

```bash
# Single JSON-LD & catalog CSV patch
ornito fix examples/sample_product.html --out fix.jsonld --csv fix.csv

# Drop-in multi-file bundle tailored to your stack (Next.js, Shopify, WordPress, ikas)
ornito fix https://your-site.com --framework nextjs --block-training-bots --out-dir ./ornito-patch
```

### 2b. Track Live AI Bot Crawls (3-Line Edge Telemetry)

See when `OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, or `GPTBot` hit your routes (zero IPs or cookies stored):

```bash
ornito telemetry snippet your-site.com --target nextjs --out src/middleware.ts
ornito telemetry snippet your-site.com --target cloudflare --out ornito-ai-bot-worker.ts
ornito telemetry classify "Mozilla/5.0; compatible; OAI-SearchBot/1.0"
```

### 3. Run the Self-Driving SEO + GEO Loop

```bash
# 1. Find striking-distance GSC pages (pos 4-15) + technical/citation opportunities
ornito loop find --gsc examples/example_gsc.csv --brand AcmeCloud --out .ornito/opps.json

# 2. Consolidate safe fixes into ONE rolling draft (guardrails quarantine unsafe edits)
ornito loop draft --opportunities .ornito/opps.json --id weekly-001 --out-dir .ornito/drafts

# 3. Review .ornito/drafts/weekly-001.md and approve
ornito loop approve --draft .ornito/drafts/weekly-001.json --by founder

# 4. Register & evaluate 14-day post-publish watch (flags ROLLBACK_RECOMMENDED on regressions)
ornito loop watch --db .ornito/loop.db --register --draft-id weekly-001 --url https://acmecloud.example/features --baseline-clicks 120 --baseline-impressions 1500 --schemas softwareapplication
```

### 4. Track AI Search Visibility, SOMV & Citation Gaps ($0 Offline Import or BYOK)

```bash
ornito visibility \
  --profile examples/example_brand_profile.json \
  --import examples/example_visibility_responses.json \
  --db .ornito/visibility.db \
  --json
```

---

## Use with Coding Agents (MCP & Skills)

### Stdio MCP Server (Claude Code, Cursor, Antigravity, Codex)

Add OrnitoRank to your MCP config:

```json
{
  "mcpServers": {
    "ornitorank": {
      "command": "ornito-mcp"
    }
  }
}
```

Exposed MCP tools (9 total):
- `ornito_audit_url` / `ornito_audit_html`
- `ornito_compile_fix`
- `ornito_compile_framework_fix` (Next.js, Shopify, WordPress, ikas)
- `ornito_telemetry_snippet` (Next.js Edge Middleware & Cloudflare Worker)
- `ornito_analyze_visibility`
- `ornito_loop_find_and_draft`
- `ornito_generate_badge`
- `ornito_prospect_domain`

### Agent Skills (`skills/`)

Copy `skills/ornito-audit`, `skills/ornito-self-driving`, or `skills/ornito-visibility` into your agent's skills directory (`~/.claude/skills/` or `.agents/skills/`).

---

## GitHub Actions CI Gate + README Badge

Block broken meta tags, blocked AI search bots, or stripped JSON-LD before they hit production:

```yaml
- name: OrnitoRank GEO & SEO Gate
  uses: emirflux/ornitorank@v0.2.0
  with:
    url: https://your-staging-site.example
    fail-under: 80
```

Generate an SVG score badge for your README:

```bash
ornito badge 94 -o badge.svg --label "Ornito AI Score"
```

---

## Safety Guardrails & Honest Metrics

- **No AI ranking guarantees:** AI answers vary across prompts; OrnitoRank focuses on deterministic technical readiness, evidence-backed citation gap analysis, and repeatable trend tracking.
- **Training vs. Search bots:** Blocking `GPTBot` or `Google-Extended` does not penalize your search readiness score when `OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, and `Googlebot` are allowed.
- **Hard loop guardrails:** The Self-Driving drafter refuses to auto-modify `robots.txt` disallow rules, delete live pages, alter tracking scripts, or fabricate missing barcodes (`TRULY_MISSING`).

---

## State of AI Search Readiness 2026 (10,500-Brand Live Benchmark)

We audited **10,500 public domains** across SaaS, AI, E-Commerce, Agencies, Indie SaaS, Competitors, and mainstream Global Web (`4,590` HTTP 200 reachable, `1,287` WAF-blocked, `216` `robots.txt` disallowed) using `ornito benchmark`:

- **Overall Readiness & Tech Gap:** Mean reachable score is **84.7/100** (median **82.0/100**). While `ai` (`95.2/100`) and `saas` (`92.7/100`) cohorts lead, mainstream **`global_web` domains average `83.7/100`**.
- **2,437 / 4,590** reachable sites (**53.1%**) are still missing core **Entity JSON-LD** (`Organization` / `SoftwareApplication` / `Product`).
- **`/llms.txt` adoption** is **11.7%** globally across all non-disallowed probes, while **264 reachable sites** block live AI search bots and **9.2%** of audited domains opt out of training bots (`GPTBot` / `Google-Extended`).

Reproduce or scale the benchmark ethically (`robots.txt`-compliant) anytime:

```bash
ornito benchmark --workers 10 --checkpoint .ornito/checkpoint.jsonl --out-dir benchmarks/state-of-ai-search-2026
```

---

## Hosted Cloud & Live Benchmarks

Need zero-setup 24/7 Google Search Console OAuth, scheduled multi-engine visibility runs, live competitor benchmarks, and white-label client reports? Visit **[ornitorank.me](https://ornitorank.me)**.

<!-- mcp-name: io.github.emirflux/ornitorank -->
