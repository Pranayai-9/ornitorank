"""Plain-language findings, standalone HTML cards, and DRAFT-only outreach copy."""
from __future__ import annotations

import html
from typing import Literal

from ornito.benchmark.runner import BenchmarkRecord

FINDING_TEXT: dict[str, dict[Literal["en", "tr"], str]] = {
    "SEARCH_BOTS_BLOCKED": {
        "en": "Search/citation bots (e.g. OAI-SearchBot or PerplexityBot) are blocked in robots.txt",
        "tr": "Arama ve atıf botları (OAI-SearchBot / PerplexityBot) robots.txt dosyasında engellenmiş",
    },
    "ROBOTS_WILDCARD_DISALLOW": {
        "en": "Wildcard `User-agent: *` disallows crawling `/` in robots.txt",
        "tr": "robots.txt içinde genel `User-agent: *` kuralı tüm site taramasını kapatıyor",
    },
    "META_NOINDEX": {
        "en": "Public homepage sets meta `noindex`, cutting off search and AI citations",
        "tr": "Ana sayfada `noindex` etiketi var; arama ve AI görünürlüğünü kapatıyor",
    },
    "META_NOSNIPPET": {
        "en": "`nosnippet` directive prevents AI assistants from quoting page excerpts",
        "tr": "`nosnippet` yönergesi yapay zekâ asistanlarının sayfadan alıntı yapmasını engelliyor",
    },
    "MISSING_ENTITY_SCHEMA": {
        "en": "Missing verified Organization / SoftwareApplication / Product JSON-LD entity data",
        "tr": "Doğrulanmış Kurumsal Kimlik / Ürün (JSON-LD) verisi eksik",
    },
    "MISSING_OPENGRAPH": {
        "en": "Missing OpenGraph (`og:title` / `og:description`) tags for answer previews",
        "tr": "Paylaşım ve AI önizleme kartları için OpenGraph (`og:title` / `og:description`) etiketleri eksik",
    },
    "MISSING_HTML_LANG": {
        "en": "Missing `lang` attribute on `<html>` root tag",
        "tr": "`<html>` etiketinde dil (`lang`) tanımlı değil",
    },
    "MISSING_CANONICAL": {
        "en": "Missing canonical link tag, splitting authority across duplicate URLs",
        "tr": "Canonical bağlantı etiketi eksik; URL otoritesi bölünebilir",
    },
    "MISSING_TITLE": {
        "en": "Missing descriptive HTML `<title>` tag",
        "tr": "Sayfa `<title>` başlığı eksik veya boş",
    },
    "MISSING_META_DESCRIPTION": {
        "en": "Missing `<meta name='description'>` summary for search snippets",
        "tr": "Arama özeti için `<meta name='description'>` açıklaması eksik",
    },
    "SITEMAP_STALE": {
        "en": "Sitemap `<lastmod>` dates are older than 90 days",
        "tr": "Site haritası (`sitemap.xml`) 90 günden eski görünüyor",
    },
    "LLMS_TXT_MISSING": {
        "en": "No `/llms.txt` AI navigation guide published yet",
        "tr": "Yapay zekâ asistanları için `/llms.txt` site rehberi henüz yayınlanmamış",
    },
    "EMPTY_LLMS_TXT": {
        "en": "`/llms.txt` exists but is nearly empty (< 40 characters)",
        "tr": "`/llms.txt` dosyası var ancak neredeyse boş (< 40 karakter)",
    },
}


def humanize_finding(code: str, locale: str = "en") -> str:
    lang: Literal["en", "tr"] = "tr" if locale == "tr" else "en"
    entry = FINDING_TEXT.get(code)
    if entry:
        return entry[lang]
    return (
        f"Teknik iyileştirme fırsatı ({code})"
        if lang == "tr"
        else f"Actionable visibility signal ({code})"
    )


def draft_outreach(
    record: BenchmarkRecord,
    opportunity_score: int,
    *,
    locale: str = "en",
    report_filename: str | None = None,
) -> tuple[str, str, str]:
    """Generate (subject, email_draft, dm_draft) grounded strictly in real observed findings."""
    findings = [humanize_finding(c, locale=locale) for c in record.top_finding_codes[:3]]
    if not findings and record.has_llms_txt is False:
        findings.append(humanize_finding("LLMS_TXT_MISSING", locale=locale))
    if not findings:
        findings.append(
            "Hazırlık puanınız güçlü; haftalık sıralama ve atıf takibiyle yerinizi koruyabilirsiniz."
            if locale == "tr"
            else "Baseline readiness is solid; weekly monitoring helps protect citations."
        )

    score_txt = f"{record.overall_score}/100" if record.overall_score is not None else "N/A"
    grade_txt = record.grade or "N/A"
    bullets = "\n".join(f"  {idx}. {item}" for idx, item in enumerate(findings, start=1))
    report_note = (
        f"\nTek sayfalık doğrulama raporu (lokal önizleme): {report_filename}\n"
        if locale == "tr" and report_filename
        else (f"\nStandalone verification report (local preview): {report_filename}\n" if report_filename else "")
    )

    if locale == "tr":
        subject = f"[TASLAK — GÖNDERME] {record.name} için AI Arama & SEO Hazırlık Skoru ({score_txt})"
        email_draft = (
            f"[TASLAK — OTOMATİK GÖNDERMEYİN]\n\n"
            f"Merhaba {record.name} ekibi,\n\n"
            f"Açık kaynak AI arama hazırlık motorumuz OrnitoRank (ornitorank.me) ile {record.domain} adresini "
            f"herkese açık sayfalar üzerinden test ettik. Sitenizin mevcut AI Hazırlık Skoru: {score_txt} (Derece {grade_txt}, Fırsat: {opportunity_score}/100).\n\n"
            f"Öne çıkan {len(findings)} somut bulgu:\n"
            f"{bullets}\n"
            f"{report_note}\n"
            f"İsterseniz bu eksikler için uydurma veri içermeyen düzeltme paketini ücretsiz önizleme olarak paylaşabiliriz. "
            f"Açık kaynak CLI ile kendi ekibiniz de ücretsiz çalıştırabilir: `pip install ornitorank && ornito audit https://{record.domain}`\n\n"
            f"İyi çalışmalar,\nOrnitoRank — ornitorank.me"
        )
        dm_draft = (
            f"[TASLAK — GÖNDERME] Merhaba! {record.domain} için açık kaynak OrnitoRank taramasında skor {score_txt} çıktı. "
            f"İlk bulgu: {findings[0]}. İsteseniz tek sayfalık ücretsiz özet kartını iletebilirim."
        )
        return subject, email_draft, dm_draft

    subject = f"[DRAFT — DO NOT SEND] Quick AI Search & GEO check for {record.name} ({score_txt})"
    email_draft = (
        f"[DRAFT — DO NOT AUTO-SEND]\n\n"
        f"Hi {record.name} team,\n\n"
        f"We ran our open-source AI search readiness auditor (OrnitoRank — ornitorank.me) on publicly accessible pages of {record.domain}. "
        f"Current AI Readiness Score: {score_txt} (Grade {grade_txt}, Opportunity: {opportunity_score}/100).\n\n"
        f"Top {len(findings)} concrete findings:\n"
        f"{bullets}\n"
        f"{report_note}\n"
        f"Happy to send over the zero-hallucination fix preview—or your engineers can reproduce everything locally in seconds via "
        f"`pip install ornitorank && ornito audit https://{record.domain}`.\n\n"
        f"Best,\nOrnitoRank — ornitorank.me"
    )
    dm_draft = (
        f"[DRAFT — DO NOT SEND] Hey! Ran {record.domain} through open-source OrnitoRank — scored {score_txt}. "
        f"Top gap spotted: {findings[0]}. Want the 1-page audit card?"
    )
    return subject, email_draft, dm_draft


def render_prospect_html_card(
    record: BenchmarkRecord,
    plain_findings: list[str],
) -> str:
    """Render a clean, standalone single-file HTML audit card for one audited brand."""
    safe_name = html.escape(record.name)
    safe_domain = html.escape(record.domain)
    safe_cohort = html.escape(record.cohort.upper())
    score_val = record.overall_score if record.overall_score is not None else "—"
    grade_val = html.escape(record.grade or record.status.upper())
    score_num = record.overall_score if record.overall_score is not None else 0
    badge_color = "#0e7c4d" if score_num >= 85 else ("#945204" if score_num >= 65 else "#b42318")

    items_html = "".join(
        f"<li>{html.escape(item)}</li>" for item in plain_findings
    ) or "<li>All baseline AI search readiness checks passed.</li>"

    search_bots_status = (
        "Open (Allowed)"
        if not record.search_bots_blocked
        else f"Blocked: {html.escape(', '.join(record.search_bots_blocked))}"
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>OrnitoRank AI Readiness Card — {safe_domain}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; padding: 32px 16px; font-family: Inter, system-ui, -apple-system, sans-serif; background: #f7f7fb; color: #0f1629; line-height: 1.55; }}
    .card {{ max-width: 720px; margin: 0 auto; background: #ffffff; border: 1px solid #e6e7f0; border-radius: 18px; padding: 28px; box-shadow: 0 18px 42px -24px rgba(15, 22, 41, 0.14); }}
    .top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; padding-bottom: 20px; border-bottom: 1px solid #e6e7f0; }}
    .brand {{ font-size: 13px; font-weight: 700; color: #7b3ff2; letter-spacing: 0.02em; }}
    h1 {{ margin: 6px 0 2px; font-size: 26px; line-height: 1.2; }}
    .meta {{ color: #5d6682; font-size: 14px; }}
    .score-box {{ text-align: right; padding: 10px 16px; border-radius: 12px; background: #f7f7fb; border: 1px solid #dcd0fe; }}
    .score {{ font-size: 32px; font-weight: 800; color: {badge_color}; line-height: 1; }}
    .grade {{ font-size: 12px; font-weight: 600; color: #434c66; margin-top: 4px; }}
    .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin: 20px 0; }}
    .cell {{ padding: 12px; border-radius: 10px; background: #f7f7fb; border: 1px solid #e6e7f0; font-size: 13px; }}
    .cell strong {{ display: block; color: #434c66; font-size: 12px; margin-bottom: 2px; }}
    h2 {{ margin: 18px 0 8px; font-size: 16px; }}
    ul {{ margin: 0; padding-left: 18px; display: grid; gap: 6px; font-size: 14px; color: #2b3248; }}
    .footer {{ margin-top: 24px; padding-top: 16px; border-top: 1px solid #e6e7f0; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; font-size: 12px; color: #5d6682; }}
    code {{ background: #f3eeff; color: #5621c7; padding: 2px 6px; border-radius: 5px; font-size: 12px; }}
  </style>
</head>
<body>
  <article class="card">
    <div class="top">
      <div>
        <div class="brand">ORNITORANK · AI SEARCH &amp; GEO DIAGNOSTIC</div>
        <h1>{safe_name}</h1>
        <div class="meta">{safe_domain} · {safe_cohort}</div>
      </div>
      <div class="score-box">
        <div class="score">{score_val}/100</div>
        <div class="grade">Grade {grade_val}</div>
      </div>
    </div>

    <div class="grid">
      <div class="cell"><strong>Search &amp; AI Bots</strong>{search_bots_status}</div>
      <div class="cell"><strong>Verified Entity JSON-LD</strong>{"Present" if record.has_entity_schema else "Missing"}</div>
      <div class="cell"><strong>AI Site Guide (/llms.txt)</strong>{"Published" if record.has_llms_txt else "Missing"}</div>
      <div class="cell"><strong>OpenGraph Previews</strong>{"Present" if record.has_opengraph else "Missing"}</div>
    </div>

    <h2>Concrete Findings</h2>
    <ul>{items_html}</ul>

    <div class="footer">
      <span>Audited at {html.escape(record.audited_at)}</span>
      <span>Reproduce free: <code>pip install ornitorank &amp;&amp; ornito audit https://{safe_domain}</code></span>
    </div>
  </article>
</body>
</html>
"""
