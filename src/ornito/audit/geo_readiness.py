"""Technical AI Search & GEO Readiness Auditor.

Measures crawlability, search-bot vs. training-bot access, meta indexing directives,
multilingual hreflang signals, entity schema hygiene, sitemap freshness, and
advisory llms.txt presence.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from bs4 import BeautifulSoup
from pydantic import BaseModel, Field

SEARCH_BOTS = ("OAI-SearchBot", "PerplexityBot", "Claude-SearchBot", "Googlebot")
TRAINING_BOTS = ("GPTBot", "ClaudeBot", "anthropic-ai", "Google-Extended")
USER_FETCHERS = ("ChatGPT-User", "Claude-User")
ALL_BOTS = SEARCH_BOTS + TRAINING_BOTS + USER_FETCHERS

ENTITY_SCHEMA_TYPES = {
    "organization",
    "corporation",
    "localbusiness",
    "softwareapplication",
    "webapplication",
    "website",
    "product",
    "productgroup",
    "medicalclinic",
    "medicalorganization",
    "dentist",
    "hospital",
    "store",
    "onlinestore",
    "service",
    "faqpage",
    "qapage",
}


class BotAccessStatus(BaseModel):
    bot: str
    category: Literal["search", "training", "user_fetcher"]
    allowed: bool
    rule: str


class ReadinessFinding(BaseModel):
    code: str
    severity: Literal["ERROR", "WARNING", "INFO"]
    message: str
    recommendation: str


class GeoReadinessReport(BaseModel):
    url: str
    score: int
    grade: str
    search_bots: dict[str, BotAccessStatus] = Field(default_factory=dict)
    training_bots: dict[str, BotAccessStatus] = Field(default_factory=dict)
    user_fetchers: dict[str, BotAccessStatus] = Field(default_factory=dict)
    has_noindex: bool = False
    has_nosnippet: bool = False
    has_html_lang: bool = False
    has_title: bool = False
    has_meta_description: bool = False
    has_opengraph: bool = False
    has_canonical: bool = False
    hreflang_locales: list[str] = Field(default_factory=list)
    has_entity_schema: bool = False
    schema_types: list[str] = Field(default_factory=list)
    has_llms_txt: bool = False
    has_llms_full_txt: bool = False
    robots_wildcard_disallow: bool = False
    sitemap_fresh: bool | None = None
    word_count: int = 0
    findings: list[ReadinessFinding] = Field(default_factory=list)


def grade_for_score(score: int) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 65:
        return "C"
    if score >= 50:
        return "D"
    return "F"


def _bot_category(bot: str) -> Literal["search", "training", "user_fetcher"]:
    if bot in SEARCH_BOTS:
        return "search"
    if bot in TRAINING_BOTS:
        return "training"
    return "user_fetcher"


def _parse_robots_groups(robots_txt: str) -> list[tuple[list[str], list[tuple[str, str]]]]:
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    current_agents: list[str] = []
    current_rules: list[tuple[str, str]] = []
    seen_rule = False

    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key_l = key.strip().lower()
        val_s = val.strip()
        if key_l == "user-agent":
            if seen_rule and current_agents:
                groups.append((current_agents, current_rules))
                current_agents = []
                current_rules = []
                seen_rule = False
            if val_s:
                current_agents.append(val_s.lower())
        elif key_l in ("allow", "disallow"):
            if current_agents:
                current_rules.append((key_l, val_s))
                seen_rule = True

    if current_agents:
        groups.append((current_agents, current_rules))
    return groups


def _eval_robots_root(rules: list[tuple[str, str]]) -> str | None:
    root_allow = any(k == "allow" and v in ("/", "/*") for k, v in rules)
    root_disallow = any(k == "disallow" and v in ("/", "/*") for k, v in rules)
    if root_allow:
        return "allowed"
    if root_disallow:
        return "blocked"
    return None


def is_crawler_allowed(robots_txt: str | None, user_agent: str = "OrnitoBot") -> bool:
    """Return True if the given crawler user-agent is allowed to fetch `/`."""
    if not robots_txt or not robots_txt.strip():
        return True
    groups = _parse_robots_groups(robots_txt)
    ua_l = user_agent.strip().lower()

    specific_rules: list[tuple[str, str]] = []
    wildcard_rules: list[tuple[str, str]] = []
    for agents, rules in groups:
        if ua_l in agents:
            specific_rules.extend(rules)
        if "*" in agents:
            wildcard_rules.extend(rules)

    if specific_rules:
        verdict = _eval_robots_root(specific_rules)
        if verdict == "blocked":
            return False
        if verdict == "allowed":
            return True

    return _eval_robots_root(wildcard_rules) != "blocked"


def has_wildcard_disallow(robots_txt: str | None) -> bool:
    """Return True if `User-agent: *` explicitly sets `Disallow: /`."""
    if not robots_txt or not robots_txt.strip():
        return False
    wildcard_rules: list[tuple[str, str]] = []
    for agents, rules in _parse_robots_groups(robots_txt):
        if "*" in agents:
            wildcard_rules.extend(rules)
    return _eval_robots_root(wildcard_rules) == "blocked"


def parse_robots_for_bots(robots_txt: str | None) -> dict[str, BotAccessStatus]:
    """Parse robots.txt User-agent groups and evaluate root access for each bot class."""
    if not robots_txt or not robots_txt.strip():
        return {
            bot: BotAccessStatus(
                bot=bot,
                category=_bot_category(bot),
                allowed=True,
                rule="default_allow",
            )
            for bot in ALL_BOTS
        }

    groups = _parse_robots_groups(robots_txt)
    wildcard_rules: list[tuple[str, str]] = []
    for agents, rules in groups:
        if "*" in agents:
            wildcard_rules.extend(rules)
    wildcard_blocked = _eval_robots_root(wildcard_rules) == "blocked"

    result: dict[str, BotAccessStatus] = {}
    for bot in ALL_BOTS:
        bot_l = bot.lower()
        specific_rules: list[tuple[str, str]] = []
        for agents, rules in groups:
            if bot_l in agents:
                specific_rules.extend(rules)

        if specific_rules:
            verdict = _eval_robots_root(specific_rules)
            if verdict == "blocked":
                allowed, rule = False, "explicit_disallow"
            elif verdict == "allowed":
                allowed, rule = True, "explicit_allow"
            elif wildcard_blocked:
                allowed, rule = False, "wildcard_disallow"
            else:
                allowed, rule = True, "default_allow"
        else:
            if wildcard_blocked:
                allowed, rule = False, "wildcard_disallow"
            else:
                allowed, rule = True, "default_allow"

        result[bot] = BotAccessStatus(
            bot=bot,
            category=_bot_category(bot),
            allowed=allowed,
            rule=rule,
        )
    return result


def _collect_schema_types(node: Any, out: set[str]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect_schema_types(item, out)
    elif isinstance(node, dict):
        t = node.get("@type")
        if isinstance(t, str):
            out.add(t.strip().lower())
        elif isinstance(t, list):
            for item in t:
                if isinstance(item, str):
                    out.add(item.strip().lower())
        for val in node.values():
            if isinstance(val, (dict, list)):
                _collect_schema_types(val, out)


def _parse_sitemap_freshness(sitemap_xml: str | None, now: datetime) -> bool | None:
    if not sitemap_xml or not sitemap_xml.strip():
        return None
    dates = re.findall(r"<lastmod>\s*(\d{4}-\d{2}-\d{2})", sitemap_xml, re.IGNORECASE)
    if not dates:
        return None
    latest: datetime | None = None
    for d in dates:
        try:
            dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if latest is None or dt > latest:
                latest = dt
        except ValueError:
            continue
    if latest is None:
        return None
    return (now - latest) <= timedelta(days=90)


def _parse_now(now_iso: str | None) -> datetime:
    if not now_iso:
        return datetime.now(timezone.utc)
    cleaned = now_iso.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def analyze_geo_readiness(
    url: str,
    html: str,
    *,
    robots_txt: str | None = None,
    llms_txt: str | None = None,
    llms_full_txt: str | None = None,
    sitemap_xml: str | None = None,
    now_iso: str | None = None,
) -> GeoReadinessReport:
    """Audit technical AI Search & GEO readiness for a webpage."""
    now = _parse_now(now_iso)
    bot_map = parse_robots_for_bots(robots_txt)
    search_bots = {b: bot_map[b] for b in SEARCH_BOTS}
    training_bots = {b: bot_map[b] for b in TRAINING_BOTS}
    user_fetchers = {b: bot_map[b] for b in USER_FETCHERS}
    robots_wildcard_disallow = has_wildcard_disallow(robots_txt)

    soup = BeautifulSoup(html or "", "html.parser")

    html_tag = soup.find("html")
    has_html_lang = bool(html_tag and (html_tag.get("lang") or "").strip())

    has_noindex = False
    has_nosnippet = False
    for meta in soup.find_all("meta"):
        name = (meta.get("name") or "").strip().lower()
        if name in ("robots", "googlebot"):
            content = (meta.get("content") or "").lower()
            if "noindex" in content:
                has_noindex = True
            if "nosnippet" in content or "max-snippet:0" in content:
                has_nosnippet = True

    title_tag = soup.find("title")
    has_title = bool(title_tag and title_tag.get_text(strip=True))

    desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    has_meta_description = bool(desc_tag and (desc_tag.get("content") or "").strip())

    og_title_tag = soup.find("meta", attrs={"property": re.compile(r"^og:title$", re.I)})
    og_desc_tag = soup.find("meta", attrs={"property": re.compile(r"^og:description$", re.I)})
    has_opengraph = bool(
        og_title_tag
        and (og_title_tag.get("content") or "").strip()
        and og_desc_tag
        and (og_desc_tag.get("content") or "").strip()
    )

    canonical_tag = soup.find("link", attrs={"rel": lambda v: v and "canonical" in [x.lower() for x in (v if isinstance(v, list) else [v])]})
    has_canonical = bool(canonical_tag and (canonical_tag.get("href") or "").strip())

    hreflang_set: set[str] = set()
    for link in soup.find_all("link"):
        rels = link.get("rel") or []
        if isinstance(rels, str):
            rels = [rels]
        if any(r.lower() == "alternate" for r in rels):
            hl = (link.get("hreflang") or "").strip().lower()
            if hl:
                hreflang_set.add(hl)
    hreflang_locales = sorted(hreflang_set)

    schema_types_set: set[str] = set()
    for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)}):
        raw_json = script.string or script.get_text() or ""
        if not raw_json.strip():
            continue
        try:
            parsed = json.loads(raw_json)
            _collect_schema_types(parsed, schema_types_set)
        except Exception:
            continue
    schema_types = sorted(schema_types_set)
    has_entity_schema = any(t in ENTITY_SCHEMA_TYPES for t in schema_types_set)

    text_content = soup.get_text(" ", strip=True)
    word_count = len(text_content.split()) if text_content else 0

    llms_stripped = (llms_txt or "").strip()
    has_llms_txt = bool(llms_stripped)
    empty_llms_txt = bool(llms_stripped and len(llms_stripped) < 40)
    has_llms_full_txt = bool(llms_full_txt and llms_full_txt.strip())
    sitemap_fresh = _parse_sitemap_freshness(sitemap_xml, now)

    findings: list[ReadinessFinding] = []
    score = 100

    blocked_search = [b for b, st in search_bots.items() if not st.allowed]
    if blocked_search:
        penalty = min(40, 12 * len(blocked_search))
        score -= penalty
        findings.append(
            ReadinessFinding(
                code="SEARCH_BOTS_BLOCKED",
                severity="ERROR",
                message=f"Search/citation crawlers blocked in robots.txt: {', '.join(blocked_search)}.",
                recommendation="Allow OAI-SearchBot, PerplexityBot, Claude-SearchBot, and Googlebot in robots.txt.",
            )
        )

    if robots_wildcard_disallow:
        findings.append(
            ReadinessFinding(
                code="ROBOTS_WILDCARD_DISALLOW",
                severity="WARNING",
                message="robots.txt contains wildcard `User-agent: *` with `Disallow: /`.",
                recommendation="Unless intentionally gating training scrapers only, explicitly Allow search bots above wildcard rules.",
            )
        )

    blocked_fetchers = [b for b, st in user_fetchers.items() if not st.allowed]
    if blocked_fetchers:
        score -= 5
        findings.append(
            ReadinessFinding(
                code="USER_FETCHERS_BLOCKED",
                severity="WARNING",
                message=f"On-demand user fetchers blocked: {', '.join(blocked_fetchers)}.",
                recommendation="Allow ChatGPT-User and Claude-User so live citations can read your pages.",
            )
        )

    if has_noindex:
        score -= 35
        findings.append(
            ReadinessFinding(
                code="META_NOINDEX",
                severity="ERROR",
                message="Page contains meta robots noindex directive.",
                recommendation="Remove noindex on public pages meant to rank in Google and AI Search.",
            )
        )

    if has_nosnippet:
        score -= 15
        findings.append(
            ReadinessFinding(
                code="META_NOSNIPPET",
                severity="WARNING",
                message="Page restricts snippets (nosnippet / max-snippet:0), limiting AI Grounding excerpts.",
                recommendation="Remove nosnippet or allow sufficient snippet length for citations.",
            )
        )

    if not has_entity_schema:
        score -= 18
        findings.append(
            ReadinessFinding(
                code="MISSING_ENTITY_SCHEMA",
                severity="WARNING",
                message="No core JSON-LD entity schema (Organization, SoftwareApplication, Product, etc.) detected.",
                recommendation="Add validated JSON-LD defining your brand/product entity and sameAs links.",
            )
        )

    if not has_title:
        score -= 8
        findings.append(
            ReadinessFinding(
                code="MISSING_TITLE",
                severity="WARNING",
                message="Missing or empty <title> tag.",
                recommendation="Add a descriptive <title> matching target user queries.",
            )
        )

    if not has_meta_description:
        score -= 5
        findings.append(
            ReadinessFinding(
                code="MISSING_META_DESCRIPTION",
                severity="WARNING",
                message="Missing or empty <meta name='description'>.",
                recommendation="Provide a clear summary meta description.",
            )
        )

    if not has_opengraph:
        score -= 2
        findings.append(
            ReadinessFinding(
                code="MISSING_OPENGRAPH",
                severity="INFO",
                message="Missing OpenGraph tags (og:title / og:description) used by answer cards and previews.",
                recommendation="Add og:title and og:description metadata matching your canonical summary.",
            )
        )

    if not has_html_lang:
        score -= 2
        findings.append(
            ReadinessFinding(
                code="MISSING_HTML_LANG",
                severity="INFO",
                message="Missing `lang` attribute on <html> root tag.",
                recommendation="Set <html lang='en'> (or appropriate locale) for accurate language targeting.",
            )
        )

    if not has_canonical:
        score -= 4
        findings.append(
            ReadinessFinding(
                code="MISSING_CANONICAL",
                severity="INFO",
                message="Missing <link rel='canonical'>.",
                recommendation="Add a canonical link to prevent duplicate URL fragmentation.",
            )
        )

    if sitemap_fresh is False:
        score -= 6
        findings.append(
            ReadinessFinding(
                code="SITEMAP_STALE",
                severity="WARNING",
                message="Sitemap <lastmod> dates are older than 90 days.",
                recommendation="Keep sitemap lastmod updated when content changes to signal freshness.",
            )
        )

    if not has_llms_txt:
        findings.append(
            ReadinessFinding(
                code="LLMS_TXT_MISSING",
                severity="INFO",
                message="No /llms.txt file detected (advisory only; not a confirmed ranking factor).",
                recommendation="Optionally publish /llms.txt as a clean markdown index for developer/AI agents.",
            )
        )
    elif empty_llms_txt:
        score -= 4
        findings.append(
            ReadinessFinding(
                code="EMPTY_LLMS_TXT",
                severity="WARNING",
                message="/llms.txt exists but is stubby (< 40 characters).",
                recommendation="Populate /llms.txt with concise product links, pricing summary, and key docs.",
            )
        )

    score = max(0, min(100, score))
    return GeoReadinessReport(
        url=url,
        score=score,
        grade=grade_for_score(score),
        search_bots=search_bots,
        training_bots=training_bots,
        user_fetchers=user_fetchers,
        has_noindex=has_noindex,
        has_nosnippet=has_nosnippet,
        has_html_lang=has_html_lang,
        has_title=has_title,
        has_meta_description=has_meta_description,
        has_opengraph=has_opengraph,
        has_canonical=has_canonical,
        hreflang_locales=hreflang_locales,
        has_entity_schema=has_entity_schema,
        schema_types=schema_types,
        has_llms_txt=has_llms_txt,
        has_llms_full_txt=has_llms_full_txt,
        robots_wildcard_disallow=robots_wildcard_disallow,
        sitemap_fresh=sitemap_fresh,
        word_count=word_count,
        findings=findings,
    )
