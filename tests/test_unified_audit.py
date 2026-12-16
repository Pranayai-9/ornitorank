"""Tests for Unified GEO + Catalog Compilation Auditor."""
from __future__ import annotations

from ornito.audit.unified import UnifiedAuditReport, audit_bundle


def test_unified_audit_saas_auto_mode_runs_geo_only():
    html = """<!doctype html>
<html lang="en">
<head>
  <title>AcmeCloud — AI-Native Workflow Engine</title>
  <meta name="description" content="Automate engineering workflows." />
  <link rel="canonical" href="https://acmecloud.example/" />
  <script type="application/ld+json">
  {"@context":"https://schema.org","@type":"SoftwareApplication","name":"AcmeCloud","url":"https://acmecloud.example"}
  </script>
</head>
<body><h1>AcmeCloud</h1><p>Developer workflow automation.</p></body>
</html>"""
    report = audit_bundle(
        "https://acmecloud.example/",
        html,
        robots_txt="User-agent: *\nAllow: /",
        llms_txt="# AcmeCloud",
        mode="auto",
    )
    assert isinstance(report, UnifiedAuditReport)
    assert report.mode_used == "geo"
    assert report.catalog is None
    assert report.compiled_jsonld is None
    assert report.overall_score >= 85
    assert report.grade in ("A", "B")


def test_unified_audit_ecommerce_auto_mode_runs_geo_and_catalog_compiler():
    html = """<!doctype html>
<html lang="en">
<head>
  <title>Trail Jacket — ShopExample</title>
  <meta name="description" content="Waterproof jacket." />
  <link rel="canonical" href="https://shop.example.com/products/trail-jacket" />
  <script src="https://cdn.shopify.com/s/files/1/theme.js"></script>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org/",
    "@type": "Product",
    "name": "Trail Jacket",
    "image": "files/jacket.jpg",
    "sku": " ",
    "offers": {
      "@type": "Offer",
      "price": "199.00",
      "priceCurrency": "USD",
      "availability": "https://schema.org/InStock",
      "seller": "ShopExample"
    }
  }
  </script>
</head>
<body>
  <h1>Trail Jacket</h1>
  <div class="shipping-info">Free shipping over $100. 30-day free returns.</div>
</body>
</html>"""
    shopify_prod = {
        "id": 12345,
        "title": "Trail Jacket",
        "handle": "trail-jacket",
        "vendor": "ShopExample",
        "variants": [
            {"id": 1, "sku": "TJ-S", "title": "Small", "price": "199.00", "barcode": "012345678905", "available": True},
            {"id": 2, "sku": "TJ-M", "title": "Medium", "price": "199.00", "barcode": "012345678912", "available": True},
        ],
        "images": [{"src": "https://cdn.shopify.com/s/files/1/jacket.jpg"}],
    }
    report = audit_bundle(
        "https://shop.example.com/products/trail-jacket",
        html,
        robots_txt="User-agent: *\nAllow: /",
        shopify_product_json=shopify_prod,
        mode="auto",
    )
    assert report.mode_used == "ecommerce"
    assert report.catalog is not None
    assert report.catalog["total_discovered_variant_count"] == 2
    assert report.compiled_jsonld is not None
    assert report.compiled_jsonld["@type"] == "ProductGroup"
    assert len(report.top_findings) >= 1
    assert 0 <= report.overall_score <= 100
