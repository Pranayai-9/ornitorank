# Contributing to OrnitoRank

Thank you for helping make AI Search (GEO) and technical SEO deterministic, transparent, and open source!

## Local Setup

```bash
git clone https://github.com/emirflux/ornitorank.git
cd ornitorank
pip install -e ".[dev]"
pytest -v
```

## Engineering Guidelines

1. **Test-Driven Development:** Add or update pytest tests in `tests/` for every new check, extraction rule, or CLI subcommand.
2. **Zero Hallucination:** Never fabricate missing structured data fields (`GTIN`, `shippingDetails`, `price`). Keep `TRULY_MISSING` strictly separated from `COMPILATION_GAP`.
3. **Polite Crawling:** Respect `robots.txt`, rate limits, and clear `OrnitoBot` identification. Never add WAF-bypass or evasion code.
4. **No Private Data:** Keep all test fixtures and examples strictly synthetic (`example.com`, `shop.example.com`, `acmecloud.example`).
