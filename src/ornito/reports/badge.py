"""Self-contained shields-style SVG Score Badge renderer."""
from __future__ import annotations

import html


def render_score_badge_svg(score: int, *, label: str = "Ornito AI Score") -> str:
    """Render a crisp, self-contained SVG badge for READMEs and CI summaries."""
    clamped = max(0, min(100, int(score)))
    if clamped >= 80:
        color = "#16a34a"
    elif clamped >= 55:
        color = "#d97706"
    else:
        color = "#dc2626"

    safe_label = html.escape(label, quote=True)
    value_text = f"{clamped}/100"

    label_width = max(72, len(label) * 7 + 16)
    value_width = max(56, len(value_text) * 8 + 16)
    total_width = label_width + value_width
    label_x = label_width / 2
    value_x = label_width + (value_width / 2)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_width}" height="20" role="img" aria-label="{safe_label}: {value_text}">'
        f'<title>{safe_label}: {value_text}</title>'
        f'<linearGradient id="s" x2="0" y2="100%"><stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
        f'<stop offset="1" stop-opacity=".1"/></linearGradient>'
        f'<clipPath id="r"><rect width="{total_width}" height="20" rx="3" fill="#fff"/></clipPath>'
        f'<g clip-path="url(#r)">'
        f'<rect width="{label_width}" height="20" fill="#18181b"/>'
        f'<rect x="{label_width}" width="{value_width}" height="20" fill="{color}"/>'
        f'<rect width="{total_width}" height="20" fill="url(#s)"/>'
        f'</g>'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" text-rendering="geometricPrecision" font-size="11">'
        f'<text x="{label_x:.1f}" y="14">{safe_label}</text>'
        f'<text x="{value_x:.1f}" y="14" font-weight="bold">{value_text}</text>'
        f'</g>'
        f'</svg>'
    )
