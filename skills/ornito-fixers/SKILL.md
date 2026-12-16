---
name: ornito-fixers
description: Auto-detect a local codebase (Next.js, Shopify, WordPress, or ikas) and compile multi-file, zero-hallucination JSON-LD, robots, and /llms.txt patches using the ornito CLI or MCP server.
---

# OrnitoRank Stack-Specific 1-Click Fixers

Use this skill whenever an engineering team or coding agent needs drop-in files rather than generic "add schema" advice.

## Quick Commands

```bash
# Auto-detect framework inside current repository and write patch files
ornito fix https://your-site.example --repo-dir . --block-training-bots --pr-command

# Target an explicit stack (nextjs | shopify | wordpress | ikas)
ornito fix https://shop.example.com --framework shopify --out-dir ./theme-patch
```

## MCP Tool

- `ornito_compile_framework_fix(url, framework, html?, block_training_bots?)`

## Guardrails

1. **Zero Hallucination:** Never synthesize GTIN/EAN codes, star ratings, or review counts that do not exist on the target page. Shopify Liquid snippets check `{% if variant.barcode != blank %}` at runtime.
2. **Search Bots Stay Open:** Generated `robots.ts`, `robots.txt.liquid`, or `robots.txt` rules keep `OAI-SearchBot`, `PerplexityBot`, `Claude-SearchBot`, and `Googlebot` allowed even when `--block-training-bots` opts out of `GPTBot`/`Google-Extended`.
3. **Human Review First:** `--pr-command` prints `git` and `gh pr create` commands for human review; never push directly to `main`.
