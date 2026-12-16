"""Tests for SVG score badge, Markdown PR summary, and self-contained HTML reports."""
from __future__ import annotations

from ornito.audit.unified import audit_bundle
from ornito.reports import render_html_report, render_markdown_report, render_score_badge_svg


def test_render_score_badge_svg_colors_and_escaping():
    svg_high = render_score_badge_svg(92, label="Ornito <AI> & SEO")
    assert "<svg" in svg_high and "</svg>" in svg_high
    assert "#16a34a" in svg_high
    assert "92/100" in svg_high
    assert "Ornito &lt;AI&gt; &amp; SEO" in svg_high

    svg_mid = render_score_badge_svg(68)
    assert "#d97706" in svg_mid

    svg_low = render_score_badge_svg(35)
    assert "#dc2626" in svg_low


def test_render_markdown_and_html_reports_are_safe_and_complete():
    html_input = """<!doctype html>
<html>
<head>
  <title>Widget <script>alert(1)</script></title>
  <link rel="canonical" href="https://shop.example.com/products/widget" />
  <script src="https://cdn.shopify.com/s/files/1/theme.js"></script>
  <script type="application/ld+json">
  {"@context":"https://schema.org","@type":"Product","name":"Widget","offers":{"@type":"Offer","price":"49.00","priceCurrency":"USD"}}
  </script>
</head>
<body><h1>Widget</h1><p>Free shipping over $50. 30-day returns.</p></body>
</html>"""
    report = audit_bundle(
        "https://shop.example.com/products/widget",
        html_input,
        robots_txt="User-agent: *\nAllow: /",
    )

    md = render_markdown_report(report)
    assert "OrnitoRank Audit" in md
    assert "OAI-SearchBot" in md
    assert "```json" in md
    assert "shop.example.com" in md

    html_out = render_html_report(report)
    assert "<!doctype html>" in html_out.lower()
    assert "ornitorank.me" in html_out
    assert "https://cdn." not in html_out
    assert "<script>alert(1)</script>" not in html_out
