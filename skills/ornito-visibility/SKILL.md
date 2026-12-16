---
name: ornito-visibility
description: Measure AI Search Visibility Rate, Share of Model Voice (SOMV), contextual sentiment, and third-party Citation Gaps across ChatGPT, Perplexity, Gemini, and OpenRouter.
---

# OrnitoRank Multi-Engine AI Visibility & Citation Gap

Use this skill to track whether AI answer engines mention and cite a brand compared to competitors, and identify the exact third-party domains feeding AI answers when the brand is absent.

## Quick Command ($0 Offline / CI Mode)

```bash
ornito visibility \
  --profile examples/example_brand_profile.json \
  --import examples/example_visibility_responses.json \
  --db .ornito/visibility.db \
  --json
```

## Key Metrics Explained

- **Presence Ladder:** `cited` (brand domain in sources) > `mentioned` (named in answer) > `absent`.
- **SOMV (Share of Model Voice):** Brand mentions divided by `(brand mentions + competitor mentions)`.
- **Citation Gaps:** Prompts where the brand is `absent` while AI engines cite third-party domains (e.g., G2, Reddit, comparison hubs).
- **Honest Framing:** AI visibility is stochastic across single prompts; track trends across repeated runs in SQLite rather than promising guaranteed #1 rankings.
