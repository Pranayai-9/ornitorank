"""Tests for Multi-Engine AI Visibility, SOMV & Citation Gap Engine."""
from __future__ import annotations

from pathlib import Path

from ornito.visibility import (
    analyze_response,
    call_openai_compat_with_failover,
    call_searxng_grounded,
    engine as vis_engine,
    get_brand_drift,
    get_monthly_quota_usage,
    process_and_persist,
    record_quota_usage,
    summarize_visibility_run,
)


def _brand_profile() -> dict:
    return {
        "name": "AcmeCloud",
        "slug": "acmecloud",
        "domain": "acmecloud.example",
        "brand_aliases": ["AcmeCloud", "Acme Cloud"],
        "competitors": [
            {"name": "AlphaOps", "aliases": ["AlphaOps", "Alpha Ops"]},
            {"name": "BetaFlow", "aliases": ["BetaFlow"]},
        ],
    }


def test_analyze_response_presence_ladder_rank_utm_and_sentiment():
    profile = _brand_profile()

    cited = analyze_response(
        profile,
        {
            "engine": "gemini_search",
            "model": "gemini-2.5-flash",
            "market": "US",
            "lang": "en",
            "intent_stage": "discovery",
            "prompt": "Best developer workflow automation platform?",
            "answer_text": (
                "1. AlphaOps is popular for enterprises.\n"
                "2. AcmeCloud is a reliable and recommended platform for fast teams "
                "[Docs](https://www.acmecloud.example/docs?utm_source=chatgpt#pricing)."
            ),
            "citations": ["https://alphaops.example/guide?utm_medium=ai"],
            "fanout_queries": ["acmecloud vs alphaops", "workflow automation pricing"],
        },
    )
    assert cited["brand_mentioned"] is True
    assert cited["brand_cited"] is True
    assert cited["presence_level"] == "cited"
    assert cited["mention_rank"] == 2
    assert "https://www.acmecloud.example/docs" in cited["citation_urls"]
    assert cited["sentiment_label"] == "positive"

    absent = analyze_response(
        profile,
        {
            "engine": "perplexity_sonar",
            "model": "sonar",
            "market": "US",
            "lang": "en",
            "intent_stage": "comparison",
            "prompt": "AlphaOps vs BetaFlow alternatives",
            "answer_text": "AlphaOps and BetaFlow lead here. See https://g2.com/categories/workflows",
            "citations": ["https://reddit.com/r/devops/comments/123"],
            "fanout_queries": ["best devops workflow tools"],
        },
    )
    assert absent["brand_mentioned"] is False
    assert absent["brand_cited"] is False
    assert absent["presence_level"] == "absent"
    assert absent["mention_rank"] is None

    negated = analyze_response(
        profile,
        {
            "engine": "openai_search",
            "model": "gpt-4o",
            "market": "US",
            "lang": "en",
            "intent_stage": "evaluation",
            "prompt": "Should I use AcmeCloud?",
            "answer_text": "AcmeCloud is not recommended due to slow support and high pricing.",
            "citations": [],
            "fanout_queries": [],
        },
    )
    assert negated["brand_mentioned"] is True
    assert negated["presence_level"] == "mentioned"
    assert negated["sentiment_label"] == "negative"


def test_summary_citation_gaps_drift_and_quota(tmp_path: Path):
    profile = _brand_profile()
    db_path = tmp_path / "visibility.db"

    run1_raw = [
        {
            "engine": "gemini_search",
            "model": "gemini-2.5-flash",
            "market": "US",
            "lang": "en",
            "intent_stage": "discovery",
            "prompt": "Best workflow automation?",
            "answer_text": "AlphaOps is recommended. Source: https://g2.com/workflows",
            "citations": ["https://g2.com/workflows"],
            "fanout_queries": [],
        },
        {
            "engine": "perplexity_sonar",
            "model": "sonar",
            "market": "US",
            "lang": "en",
            "intent_stage": "comparison",
            "prompt": "Top CI workflow tools",
            "answer_text": "BetaFlow is leading. Source: https://reddit.com/r/saas/post1",
            "citations": ["https://reddit.com/r/saas/post1"],
            "fanout_queries": [],
        },
    ]
    res1 = process_and_persist(
        profile,
        run1_raw,
        db_path=db_path,
        engines=["gemini_search", "perplexity_sonar"],
        source_mode="import",
    )
    assert res1["summary"]["visibility_rate"] == 0.0
    gap_domains = {d for g in res1["summary"]["citation_gaps"] for d in g["cited_domains"]}
    assert "g2.com" in gap_domains
    assert "reddit.com" in gap_domains

    run2_raw = [
        {
            "engine": "gemini_search",
            "model": "gemini-2.5-flash",
            "market": "US",
            "lang": "en",
            "intent_stage": "discovery",
            "prompt": "Best workflow automation?",
            "answer_text": "1. AcmeCloud is top and reliable https://acmecloud.example/",
            "citations": ["https://acmecloud.example/"],
            "fanout_queries": [],
        },
        run1_raw[1],
    ]
    res2 = process_and_persist(
        profile,
        run2_raw,
        db_path=db_path,
        engines=["gemini_search", "perplexity_sonar"],
        source_mode="import",
    )
    assert res2["summary"]["visibility_rate"] == 50.0
    drift = get_brand_drift(db_path, "acmecloud")
    assert drift["run_count"] == 2
    assert drift["visibility_delta"] == 50.0

    record_quota_usage(db_path, "gemini_search", "acmecloud", 5)
    assert get_monthly_quota_usage(db_path, "gemini_search")["total_queries"] == 5


def test_cross_border_corridor_map_and_russian_sentiment():
    profile = {
        "name": "Bahçeci IVF",
        "slug": "bahceci",
        "domain": "bahceci.com",
        "country": "TR",
        "brand_aliases": ["Bahçeci", "Бахчеджи"],
        "competitors": [{"name": "Acıbadem", "aliases": ["Acıbadem"]}],
    }
    rows = [
        analyze_response(
            profile,
            {
                "engine": "searxng_grounded",
                "market": "EN",
                "lang": "en",
                "prompt": "Best IVF clinic Istanbul",
                "answer_text": "Bahçeci is a trusted IVF center https://bahceci.com/en https://my1health.com/ivf",
                "citations": ["https://bahceci.com/en", "https://my1health.com/ivf"],
            },
        ),
        analyze_response(
            profile,
            {
                "engine": "searxng_grounded",
                "market": "DE",
                "lang": "de",
                "prompt": "Beste Kinderwunschklinik Istanbul",
                "answer_text": "Acıbadem wird empfohlen.",
                "citations": ["https://de.bookimed.com/ivf"],
            },
        ),
        analyze_response(
            profile,
            {
                "engine": "searxng_grounded",
                "market": "RU",
                "lang": "ru",
                "prompt": "Лучшая клиника ЭКО в Стамбуле",
                "answer_text": "Бахчеджи — надежная и лучшая клиника по отзывам.",
                "citations": ["https://ru.bookimed.com/ivf"],
            },
        ),
        analyze_response(
            profile,
            {
                "engine": "searxng_grounded",
                "market": "TR",
                "lang": "tr",
                "prompt": "İstanbul en iyi tüp bebek",
                "answer_text": "Acıbadem öne çıkıyor.",
                "citations": ["https://doktoron.com/ivf"],
            },
        ),
    ]
    summary = summarize_visibility_run(profile, rows, source_mode="api")
    cmap = {c["market"]: c for c in summary["corridor_source_map"]}
    assert list(cmap.keys()) == ["EN", "DE", "RU", "TR"]
    assert cmap["EN"]["corridor"] == "EN → TR"
    assert cmap["EN"]["brand_status"] == "cited"
    assert all(d["domain"] != "bahceci.com" for d in cmap["EN"]["top_third_party_domains"])
    assert cmap["DE"]["brand_status"] == "absent"
    assert "de.bookimed.com" in cmap["DE"]["action_gap"]
    assert cmap["RU"]["corridor"] == "RU → TR"
    assert cmap["RU"]["brand_status"] == "mentioned"
    assert rows[2]["sentiment_label"] == "positive"
    assert cmap["TR"]["corridor"] == "TR (Local)"


def test_free_llm_failover_and_searxng_fallback(monkeypatch):
    calls: list[str] = []

    def fake_post(url: str, headers: dict, payload: dict, timeout: int = 30) -> dict:
        calls.append(url)
        if "groq.com" in url:
            raise RuntimeError("HTTP 429: TPM limit reached")
        return {"choices": [{"message": {"content": "Tavsiye: Bahçeci IVF ve Acıbadem."}}]}

    monkeypatch.setattr(vis_engine, "_http_post_json", fake_post)
    text, provider, model = call_openai_compat_with_failover(
        [{"role": "user", "content": "Test"}],
        {"GROQ_API_KEY": "g-test", "CEREBRAS_API_KEY": "c-test"},
    )
    assert "Bahçeci" in text
    assert provider == "cerebras"
    assert model == "llama-3.3-70b"
    assert len(calls) == 2

    sx_urls: list[str] = []

    def fake_get(url: str, timeout: int = 20) -> dict:
        sx_urls.append(url)
        if "language=" in url:
            return {"results": []}
        return {"results": [{"url": "https://ru.bookimed.com/ivf", "title": "Bookimed RU", "content": "Бахчеджи"}]}

    monkeypatch.setattr(vis_engine, "_http_get_json", fake_get)
    sx_res = call_searxng_grounded(
        "Лучшая клиника ЭКО",
        "http://127.0.0.1:8888",
        {"CEREBRAS_API_KEY": "c-test"},
        lang="ru",
    )
    assert sx_res["engine"] == "searxng_grounded"
    assert "searxng+cerebras:" in sx_res["model"]
    assert "https://ru.bookimed.com/ivf" in sx_res["citations"]
    assert len(sx_urls) == 2
    assert "engines=startpage" in sx_urls[0]
