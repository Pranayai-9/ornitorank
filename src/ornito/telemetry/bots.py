"""Deterministic AI search, user-fetcher, training bot & human AI referral classifier."""
from __future__ import annotations

from typing import Literal
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel

BotCategory = Literal["search", "user_fetcher", "training", "ai_referral", "unknown"]


class BotClassification(BaseModel):
    bot_name: str
    category: BotCategory
    vendor: str
    is_ai_bot: bool


# Ordered from most specific to least specific substring so combined strings match accurately.
AI_BOT_SIGNATURES: tuple[tuple[str, str, BotCategory, str], ...] = (
    ("oai-searchbot", "OAI-SearchBot", "search", "OpenAI"),
    ("chatgpt-user", "ChatGPT-User", "user_fetcher", "OpenAI"),
    ("gptbot", "GPTBot", "training", "OpenAI"),
    ("perplexity-user", "Perplexity-User", "user_fetcher", "Perplexity"),
    ("perplexitybot", "PerplexityBot", "search", "Perplexity"),
    ("claude-searchbot", "Claude-SearchBot", "search", "Anthropic"),
    ("claude-user", "Claude-User", "user_fetcher", "Anthropic"),
    ("claudebot", "ClaudeBot", "training", "Anthropic"),
    ("anthropic-ai", "anthropic-ai", "training", "Anthropic"),
    ("google-extended", "Google-Extended", "training", "Google"),
    ("googlebot", "Googlebot", "search", "Google"),
    ("applebot-extended", "Applebot-Extended", "training", "Apple"),
    ("bytespider", "Bytespider", "training", "ByteDance"),
    ("ccbot", "CCBot", "training", "Common Crawl"),
)


def classify_bot(user_agent: str) -> BotClassification:
    """Classify a User-Agent string without logging or inspecting client IPs."""
    ua = (user_agent or "").strip()
    ua_low = ua.lower()
    if not ua_low:
        return BotClassification(bot_name="unknown", category="unknown", vendor="unknown", is_ai_bot=False)

    for needle, canonical, category, vendor in AI_BOT_SIGNATURES:
        if needle in ua_low:
            return BotClassification(
                bot_name=canonical,
                category=category,
                vendor=vendor,
                is_ai_bot=True,
            )

    return BotClassification(bot_name="human_or_other", category="unknown", vendor="other", is_ai_bot=False)


AI_REFERRAL_DOMAINS: tuple[tuple[str, str, str], ...] = (
    ("chatgpt.com", "ChatGPT", "OpenAI"),
    ("chat.openai.com", "ChatGPT", "OpenAI"),
    ("perplexity.ai", "Perplexity", "Perplexity"),
    ("claude.ai", "Claude", "Anthropic"),
    ("gemini.google.com", "Gemini", "Google"),
    ("copilot.microsoft.com", "Copilot", "Microsoft"),
    ("grok.com", "Grok", "xAI"),
    ("x.ai", "Grok", "xAI"),
    ("deepseek.com", "DeepSeek", "DeepSeek"),
    ("you.com", "You.com", "You.com"),
    ("phind.com", "Phind", "Phind"),
)

_AI_UTM_KEYWORDS: tuple[tuple[str, str, str], ...] = (
    ("chatgpt", "ChatGPT", "OpenAI"),
    ("openai", "ChatGPT", "OpenAI"),
    ("perplexity", "Perplexity", "Perplexity"),
    ("claude", "Claude", "Anthropic"),
    ("gemini", "Gemini", "Google"),
    ("copilot", "Copilot", "Microsoft"),
    ("grok", "Grok", "xAI"),
    ("deepseek", "DeepSeek", "DeepSeek"),
)


class ReferralClassification(BaseModel):
    source_name: str
    vendor: str
    referer_host: str
    matched_via: Literal["referer", "utm_source", "none"]
    is_ai_referral: bool


def _extract_referer_host(referer: str) -> str:
    raw = (referer or "").strip().lower()
    if not raw:
        return ""
    if "://" in raw:
        host = urlparse(raw).hostname or ""
    else:
        host = raw.split("/", 1)[0].split(":", 1)[0]
    return host.removeprefix("www.")


def classify_ai_referral(
    referer: str = "",
    *,
    url: str = "",
    utm_source: str = "",
) -> ReferralClassification:
    """Classify human referral visits originating from AI search assistants (bare hostname / utm_source only)."""
    ref_host = _extract_referer_host(referer)
    if ref_host:
        for dom, source_name, vendor in AI_REFERRAL_DOMAINS:
            if ref_host == dom or ref_host.endswith("." + dom):
                return ReferralClassification(
                    source_name=source_name,
                    vendor=vendor,
                    referer_host=ref_host,
                    matched_via="referer",
                    is_ai_referral=True,
                )

    utm = (utm_source or "").strip().lower()
    if not utm and url:
        try:
            qs = parse_qs(urlparse(url).query)
            utm = str((qs.get("utm_source") or [""])[0]).strip().lower()
        except Exception:
            utm = ""

    if utm:
        for kw, source_name, vendor in _AI_UTM_KEYWORDS:
            if kw in utm:
                return ReferralClassification(
                    source_name=source_name,
                    vendor=vendor,
                    referer_host=ref_host,
                    matched_via="utm_source",
                    is_ai_referral=True,
                )

    return ReferralClassification(
        source_name="direct_or_other",
        vendor="other",
        referer_host=ref_host,
        matched_via="none",
        is_ai_referral=False,
    )
