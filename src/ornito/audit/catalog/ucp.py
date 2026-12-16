"""Universal Commerce Protocol (UCP) Profile Auditor (`/.well-known/ucp`).

Clean-room adaptation of MIT-licensed `claude-seo/scripts/ucp_check.py`.
Validates a store's `/.well-known/ucp` business profile against the UCP specification
(ucp.dev) and reports forward-looking agentic commerce readiness as an `INFORMATION`
opportunity (never a hard scoring penalty when absent).
"""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse

from .fetcher import Fetcher

KNOWN_CAPABILITIES = {
    "dev.ucp.shopping.checkout": "Initiate checkout, return totals + payment intent",
    "dev.ucp.shopping.fulfillment": "Quote shipping options + delivery windows",
    "dev.ucp.shopping.discount": "Apply promo codes / loyalty discounts",
    "dev.ucp.shopping.cart": "Add / remove / update items in agent-managed carts",
    "dev.ucp.shopping.catalog": "Search / list products via agent queries",
    "dev.ucp.shopping.catalog.search": "Catalog search",
    "dev.ucp.shopping.catalog.lookup": "Catalog lookup by product ID",
    "dev.ucp.common.identity_linking": "Account and identity linking",
    "dev.ucp.shopping.order": "Order status, lookup, history",
    "dev.ucp.shopping.returns": "Return initiation + status",
}

UCP_TRANSPORTS = {"rest", "mcp", "a2a", "embedded"}
UCP_VERSION_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def discovery_url_for(site: str) -> str:
    """Return the canonical UCP discovery URL (`https://<host>/.well-known/ucp`) for a site."""
    parsed = urlparse(site)
    if not parsed.scheme:
        site = "https://" + site
        parsed = urlparse(site)
    base = f"{parsed.scheme}://{parsed.netloc}/"
    return urljoin(base, ".well-known/ucp")


def parse_ucp_profile(payload: str) -> dict[str, Any]:
    """Parse a UCP business profile JSON string and return structural findings."""
    report: dict[str, Any] = {
        "valid_json": False,
        "valid_ucp": False,
        "version": None,
        "supported_versions": [],
        "services": [],
        "capabilities": [],
        "issues": [],
        "unknown_capabilities": [],
    }
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        report["issues"].append(f"invalid-json: {exc.msg} (line {exc.lineno})")
        return report
    except RecursionError:
        report["issues"].append("invalid-json: nesting too deep")
        return report

    if not isinstance(data, dict):
        report["issues"].append("profile-not-object")
        return report
    report["valid_json"] = True

    ucp = data.get("ucp")
    if not isinstance(ucp, dict):
        report["issues"].append("missing-ucp-root")
        if "capabilities" in data or "merchant" in data:
            report["issues"].append(
                "flat-profile: fields must sit under a root 'ucp' object per UCP spec"
            )
        return report

    version = ucp.get("version")
    if not isinstance(version, str) or not UCP_VERSION_RE.match(version):
        report["issues"].append("version-missing-or-not-a-date")
    else:
        report["version"] = version

    supported = ucp.get("supported_versions")
    if isinstance(supported, dict):
        report["supported_versions"] = sorted(supported.keys())
    elif isinstance(supported, list):
        report["supported_versions"] = sorted(str(x) for x in supported)

    services = ucp.get("services")
    if not isinstance(services, dict) or not services:
        report["issues"].append("missing-services")
    else:
        for name, variants in services.items():
            if not isinstance(variants, list):
                report["issues"].append(f"service-{name}-not-a-list")
                continue
            for variant in variants:
                if not isinstance(variant, dict):
                    report["issues"].append(f"service-{name}-variant-not-object")
                    continue
                entry: dict[str, Any] = {
                    "id": name,
                    "version": variant.get("version"),
                    "transport": variant.get("transport"),
                    "endpoint": variant.get("endpoint"),
                    "issues": [],
                }
                transport = variant.get("transport")
                if not isinstance(transport, str) or transport not in UCP_TRANSPORTS:
                    entry["issues"].append("unknown-transport")
                if not variant.get("version"):
                    entry["issues"].append("missing-version")
                endpoint = variant.get("endpoint")
                if endpoint is not None and not isinstance(endpoint, str):
                    entry["issues"].append("endpoint-not-a-string")
                    entry["endpoint"] = None
                elif transport in ("rest", "mcp", "a2a") and not endpoint:
                    entry["issues"].append("missing-endpoint")
                report["services"].append(entry)

    caps = ucp.get("capabilities")
    if not isinstance(caps, dict) or not caps:
        report["issues"].append("missing-capabilities")
    else:
        for name, variants in caps.items():
            if name not in KNOWN_CAPABILITIES:
                report["unknown_capabilities"].append(name)
            if not isinstance(variants, list):
                report["issues"].append(f"capability-{name}-not-a-list")
                continue
            for variant in variants:
                if not isinstance(variant, dict):
                    report["issues"].append(f"capability-{name}-variant-not-object")
                    continue
                entry = {
                    "id": name,
                    "version": variant.get("version"),
                    "extends": variant.get("extends"),
                    "issues": [],
                }
                for field in ("version", "spec", "schema"):
                    if not variant.get(field):
                        entry["issues"].append(f"missing-{field}")
                report["capabilities"].append(entry)

    total_issues = len(report["issues"]) + sum(
        len(item["issues"]) for item in report["services"] + report["capabilities"]
    )
    report["valid_ucp"] = total_issues == 0 and bool(report["version"])
    return report


def check_ucp_opportunity(fetcher: Fetcher, site: str) -> dict[str, Any]:
    """Fetch `/.well-known/ucp` via Ornito's polite `Fetcher` and return an audit dict."""
    url = discovery_url_for(site)
    res = fetcher.get(url, check_robots=False)
    report: dict[str, Any] = {
        "site": site,
        "discovery_url": url,
        "profile_present": False,
        "status_code": res.status,
        "parse": None,
        "status": "opportunity",
        "summary": "",
    }
    if not res.ok:
        if res.status == 404:
            report["summary"] = "no-ucp-profile (forward-looking agentic commerce opportunity)"
        else:
            report["summary"] = f"no-ucp-profile ({res.error or f'http_{res.status}'})"
        return report

    parsed = parse_ucp_profile(res.text)
    report["profile_present"] = parsed["valid_json"]
    report["parse"] = parsed
    n_caps = len({c["id"] for c in parsed["capabilities"]})
    n_issues = len(parsed["issues"]) + sum(
        len(item["issues"]) for item in parsed["services"] + parsed["capabilities"]
    )
    if parsed["valid_ucp"]:
        report["status"] = "valid"
        report["summary"] = f"UCP {parsed['version']} active ({n_caps} capabilities, 0 issues)"
    else:
        report["status"] = "invalid"
        report["summary"] = f"UCP profile found with {n_issues} structural issue(s)"
    return report
