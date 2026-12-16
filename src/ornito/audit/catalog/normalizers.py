"""Deterministic normalization and identifier check-digit validation helpers.

Uses `python-stdnum` (`stdnum.ean`, `stdnum.isbn`) to verify GTIN-8, GTIN-12 (UPC),
GTIN-13 (EAN), GTIN-14, and ISBN check digits. Check-digit validity confirms mathematical
format, never product identity on its own.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlencode, urljoin, urlparse, urlunparse

from stdnum import ean, isbn

CURRENCY_MAP = {
    "₺": "TRY",
    "TL": "TRY",
    "TRY": "TRY",
    "$": "USD",
    "USD": "USD",
    "US$": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
    "CAD": "CAD",
    "AUD": "AUD",
}

ISO_CURRENCIES = {"TRY", "USD", "EUR", "GBP", "CAD", "AUD", "CHF", "SEK", "NOK", "DKK", "PLN", "JPY", "AED", "SAR"}

AVAILABILITY_MAP = {
    "instock": "https://schema.org/InStock",
    "in_stock": "https://schema.org/InStock",
    "in stock": "https://schema.org/InStock",
    "available": "https://schema.org/InStock",
    "true": "https://schema.org/InStock",
    "1": "https://schema.org/InStock",
    "stokta": "https://schema.org/InStock",
    "stokta var": "https://schema.org/InStock",
    "outofstock": "https://schema.org/OutOfStock",
    "out_of_stock": "https://schema.org/OutOfStock",
    "out of stock": "https://schema.org/OutOfStock",
    "unavailable": "https://schema.org/OutOfStock",
    "soldout": "https://schema.org/OutOfStock",
    "sold out": "https://schema.org/OutOfStock",
    "false": "https://schema.org/OutOfStock",
    "0": "https://schema.org/OutOfStock",
    "tukendi": "https://schema.org/OutOfStock",
    "tükendi": "https://schema.org/OutOfStock",
    "stokta yok": "https://schema.org/OutOfStock",
    "preorder": "https://schema.org/PreOrder",
    "pre_order": "https://schema.org/PreOrder",
    "pre-order": "https://schema.org/PreOrder",
    "backorder": "https://schema.org/BackOrder",
    "limitedavailability": "https://schema.org/LimitedAvailability",
}

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gclid", "fbclid", "msclkid", "twclid", "_pos", "_sid", "_ss",
}


def validate_gtin(raw: Any) -> dict[str, Any]:
    """Validate whether a candidate string/int is a mathematically valid GTIN-8/12/13/14 or ISBN.

    Returns:
        {
            "raw": str,
            "digits": str,
            "valid": bool,
            "format": "GTIN-8" | "GTIN-12" | "GTIN-13" | "GTIN-14" | "ISBN-10" | "ISBN-13" | None,
            "reason": str,
        }
    """
    if raw is None:
        return {"raw": "", "digits": "", "valid": False, "format": None, "reason": "empty"}
    s = str(raw).strip()
    if not s:
        return {"raw": s, "digits": "", "valid": False, "format": None, "reason": "empty"}

    # Clean hyphens and spaces only
    compact = re.sub(r"[\s\-]", "", s)
    if not compact:
        return {"raw": s, "digits": "", "valid": False, "format": None, "reason": "empty"}

    # Reject trivial repeated digits like 0000000000000 or 1111111111111
    if len(set(compact)) == 1:
        return {"raw": s, "digits": compact, "valid": False, "format": None, "reason": "trivial_repeated_digits"}

    # Standard EAN / GTIN-8, 12, 13, 14 (all digits)
    if compact.isdigit() and len(compact) in (8, 12, 13, 14):
        if ean.is_valid(compact):
            fmt = f"GTIN-{len(compact)}"
            return {"raw": s, "digits": compact, "valid": True, "format": fmt, "reason": "valid_check_digit"}
        return {
            "raw": s,
            "digits": compact,
            "valid": False,
            "format": f"GTIN-{len(compact)}",
            "reason": "invalid_check_digit",
        }

    # ISBN-10 (may end with X)
    if len(compact) == 10 and isbn.is_valid(compact):
        return {"raw": s, "digits": compact.upper(), "valid": True, "format": "ISBN-10", "reason": "valid_isbn10"}

    return {"raw": s, "digits": compact, "valid": False, "format": None, "reason": "invalid_length_or_chars"}


def parse_price(raw: Any, *, is_cents: bool = False) -> float | None:
    """Parse a price from float/int or localized string (e.g. '1.299,90 TL', '29.99', 85000 cents)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw) / 100.0 if is_cents else float(raw)
        return round(val, 2) if val >= 0 else None

    s = str(raw).strip()
    if not s:
        return None

    # Extract number tokens
    m = re.search(r"(\d[\d\.,\s]*\d|\d+)", s)
    if not m:
        return None
    num_str = re.sub(r"\s+", "", m.group(1))

    # Disambiguate Turkish/European '1.299,90' vs US '1,299.90' vs '1.299'
    if "," in num_str and "." in num_str:
        if num_str.rfind(",") > num_str.rfind("."):
            # 1.299,90 -> 1299.90
            num_str = num_str.replace(".", "").replace(",", ".")
        else:
            # 1,299.90 -> 1299.90
            num_str = num_str.replace(",", "")
    elif "," in num_str:
        parts = num_str.split(",")
        if len(parts[-1]) in (1, 2):
            num_str = "".join(parts[:-1]) + "." + parts[-1]
        else:
            num_str = "".join(parts)
    elif "." in num_str:
        parts = num_str.split(".")
        # If multiple dots (e.g. 1.250.000) or exactly 3 trailing digits with no cents in Turkish style (e.g. "1.299 TL")
        if len(parts) > 2:
            num_str = "".join(parts)
        elif len(parts) == 2 and len(parts[1]) == 3 and ("tl" in s.lower() or "₺" in s or "try" in s.lower()):
            num_str = "".join(parts)

    try:
        val = float(num_str)
        if is_cents:
            val /= 100.0
        return round(val, 2) if val >= 0 else None
    except ValueError:
        return None


def normalize_currency(raw: Any) -> str | None:
    if raw is None:
        return None
    s = str(raw).strip().upper()
    if not s:
        return None
    if s in CURRENCY_MAP:
        return CURRENCY_MAP[s]
    if s in ISO_CURRENCIES:
        return s
    for sym, iso in CURRENCY_MAP.items():
        if sym in s:
            return iso
    return None


def normalize_availability(raw: Any) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, bool):
        return "https://schema.org/InStock" if raw else "https://schema.org/OutOfStock"
    s = str(raw).strip()
    if not s:
        return None
    # Strip schema.org prefix if present
    clean = re.sub(r"^https?://schema\.org/", "", s, flags=re.I).strip().lower()
    if clean in AVAILABILITY_MAP:
        return AVAILABILITY_MAP[clean]
    return None


def normalize_url(url: str | None, base_url: str = "") -> str | None:
    """Resolve relative or protocol-relative URLs and strip tracking query parameters."""
    if not url or not isinstance(url, str):
        return None
    u = url.strip()
    if not u:
        return None
    if u.startswith("//"):
        u = "https:" + u
    elif not re.match(r"^https?://", u, re.I):
        if not base_url:
            return None
        u = urljoin(base_url, u)

    parsed = urlparse(u)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None

    q = parse_qs(parsed.query, keep_blank_values=True)
    clean_q = {k: v for k, v in sorted(q.items()) if k.lower() not in TRACKING_PARAMS}
    path = parsed.path.rstrip("/") if parsed.path != "/" else "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", urlencode(clean_q, doseq=True), ""))


def is_valid_absolute_image_url(url: Any) -> bool:
    """Check if the raw image URL in structured data is already a valid http/https absolute URL (not relative like 'files/foo.jpg')."""
    if not url or not isinstance(url, str):
        return False
    u = url.strip()
    return bool(re.match(r"^https?://[^/\s]+\.[^/\s]+", u, re.I))
