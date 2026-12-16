---
name: ornito-self-driving
description: Run OrnitoRank's 4-step Self-Driving SEO + GEO growth loop (Find -> Single Rolling Draft -> Human Approve -> 14-Day Watch & Rollback) with strict safety guardrails.
---

# OrnitoRank Self-Driving SEO + GEO Loop

Use this skill to turn Google Search Console performance data, technical GEO/Catalog audits, and AI Citation Gaps into **one consolidated, human-approved rolling draft**, then monitor shipped pages for 14 days.

## Workflow

1. **Find** striking-distance non-brand pages (positions 4–15) and technical/citation gaps:
   ```bash
   ornito loop find --gsc examples/example_gsc.csv --brand AcmeCloud --out .ornito/opps.json
   ```
2. **Draft** all safe patches into ONE rolling draft (`PENDING`):
   ```bash
   ornito loop draft --opportunities .ornito/opps.json --id weekly-001 --out-dir .ornito/drafts
   ```
3. **Human Approve** (review `.ornito/drafts/weekly-001.md` first):
   ```bash
   ornito loop approve --draft .ornito/drafts/weekly-001.json --by founder
   ```
4. **Watch (14 Days)** after publishing:
   ```bash
   ornito loop watch --db .ornito/loop.db --register --draft-id weekly-001 --url https://acmecloud.example/features --baseline-clicks 120 --baseline-impressions 1500 --schemas softwareapplication
   ornito loop watch --db .ornito/loop.db --evaluate --watch-id 1 --http-status 200 --clicks 135 --impressions 1650 --days 7 --schemas softwareapplication
   ```

## Hard Safety Guardrails

- Agents **NEVER** auto-modify `robots.txt` disallow rules, delete live pages, alter tracking scripts, or fabricate GTINs. Any such action is quarantined into `manual_review_items`.
- `evaluate` automatically flags `ROLLBACK_RECOMMENDED` (exit code `2`) if HTTP != 200, expected JSON-LD schema disappears, or clicks drop `>= 25%` (for pages with `baseline_clicks >= 20` after day 3).
