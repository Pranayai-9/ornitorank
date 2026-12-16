"""Synthetic multi-platform test corpus & regression test suite for Ornito Intelligence Engine.

Covers all required storefronts (Shopify, ikas, Ticimax, IdeaSoft, Custom) and all 12 edge cases:
  1. Missing JSON-LD (Shopify / Custom)
  2. Microdata-only product data (IdeaSoft)
  3. Embedded JS data (`__NEXT_DATA__` for ikas, `productDetailModel` for Ticimax)
  4. Conflicting prices (HTML/JS 1299 TL vs JSON-LD 1399 TL)
  5. Truly missing GTIN (Never hallucinated)
  6. Invalid GTIN checksum (Caught via python-stdnum)
  7. Multiple variants (11 Shopify variants -> ProductGroup compilation)
  8. Missing shipping details (Visible HTML text -> COMPILATION_GAP)
  9. Missing return policy (Visible HTML text -> COMPILATION_GAP)
  10. Malformed JSON-LD (Syntax error caught explicitly)
  11. Blocked / WAF / JS-shell pages (Classified accurately, no false claims)
  12. Ambiguous product identity (Related product block on same page not merged)
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from ornito.audit.catalog import (
    CrawlStatus,
    GapState,
    MatchConfidence,
    Severity,
    SourceType,
    analyze_pdp,
    capture_baseline,
    check_ucp_opportunity,
    compare_to_baseline,
    db,
    parse_ucp_profile,
    render_csv_string,
    validate_gtin,
    validate_jsonld,
    verify,
)
from ornito.audit.catalog.fetcher import Result


# ==============================================================================
# FIXTURE 1: Shopify Storefront (Broken relative image, blank SKU, 1/3 variants in JSON-LD)
# ==============================================================================
SHOPIFY_HTML_PARTIAL_LD = """<!doctype html>
<html lang="tr">
<head>
  <link rel="canonical" href="https://www.shop.example.com/products/classic-discovery-set" />
  <script src="https://cdn.shopify.com/s/files/1/theme.js"></script>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org/",
    "@type": "Product",
    "name": "KLASİK KEŞİF SETİ",
    "image": "files/yirga_guatamela_colombia.jpg",
    "sku": " ",
    "offers": {
      "@type": "Offer",
      "price": "850.00",
      "priceCurrency": "TRY",
      "availability": "https://schema.org/InStock",
      "seller": "RoastCraft"
    }
  }
  </script>
</head>
<body>
  <h1>KLASİK KEŞİF SETİ</h1>
  <div class="shipping-banner">1000 TL üzeri ücretsiz kargo! 14 gün içinde ücretsiz iade garantisi.</div>
</body>
</html>
"""

SHOPIFY_BACKEND_JSON = {
    "id": 99887766,
    "title": "KLASİK KEŞİF SETİ",
    "handle": "classic-discovery-set",
    "vendor": "RoastCraft",
    "body_html": "<p>Özel çekirdek kahve keşif paketi.</p>",
    "featured_image": "//cdn.shopify.com/s/files/1/yirga_guatamela_colombia.jpg",
    "variants": [
        {"id": 101, "title": "Çekirdek Kahve", "sku": "CS-DISC-01", "price": "850.00", "available": True, "barcode": "8680000000013"},
        {"id": 102, "title": "V60 (Hario)", "sku": "CS-DISC-02", "price": "850.00", "available": True, "barcode": ""},
        {"id": 103, "title": "Espresso", "sku": "CS-DISC-03", "price": "850.00", "available": False, "barcode": ""},
    ],
}


# ==============================================================================
# FIXTURE 2: IdeaSoft Storefront (Microdata-only, zero JSON-LD)
# ==============================================================================
IDEASOFT_MICRODATA_ONLY_HTML = """<!doctype html>
<html lang="tr">
<head>
  <script src="https://st1.myideasoft.com/idea.js"></script>
</head>
<body>
  <div itemscope itemtype="https://schema.org/Product">
    <h1 itemprop="name">FurnitureCraft Ergonomik Çalışma Koltuğu</h1>
    <meta itemprop="sku" content="BLN-ERG-900" />
    <meta itemprop="gtin13" content="4006381333931" />
    <img itemprop="image" src="https://st1.myideasoft.com/shop/bln/chair.jpg" />
    <div itemprop="brand" itemscope itemtype="https://schema.org/Brand">
      <meta itemprop="name" content="FurnitureCraft" />
    </div>
    <div itemprop="offers" itemscope itemtype="https://schema.org/Offer">
      <span itemprop="price" content="4599.00">4.599,00 TL</span>
      <meta itemprop="priceCurrency" content="TRY" />
      <link itemprop="availability" href="https://schema.org/InStock" />
    </div>
  </div>
  <p>Aynı gün kargo ve 30 gün içinde iade imkanı.</p>
</body>
</html>
"""


# ==============================================================================
# FIXTURE 3: ikas Storefront (`__NEXT_DATA__` has GTIN & 2 variants; JSON-LD missing GTIN & 2nd variant)
# ==============================================================================
IKAS_NEXT_DATA_HTML = """<!doctype html>
<html lang="tr">
<head>
  <link rel="preconnect" href="https://cdn.myikas.com" />
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "Whey Protein 400g",
    "image": "https://cdn.myikas.com/images/whey.jpg",
    "description": "Yüksek saflıkta protein tozu.",
    "brand": {"@type": "Brand", "name": "ProteinOcean"},
    "offers": {
      "@type": "Offer",
      "price": "599.00",
      "priceCurrency": "TRY",
      "availability": "https://schema.org/InStock"
    }
  }
  </script>
  <script id="__NEXT_DATA__" type="application/json">
  {
    "props": {
      "pageProps": {
        "product": {
          "id": "ikas-prod-1",
          "name": "Whey Protein 400g",
          "brand": {"name": "ProteinOcean"},
          "variants": [
            {
              "id": "v1",
              "name": "Çikolata",
              "sku": "PO-WHEY-CHOC",
              "barcodeList": ["8682345600001"],
              "prices": [{"sellPrice": 599.0, "currencyCode": "TRY"}],
              "available": true
            },
            {
              "id": "v2",
              "name": "Çilek",
              "sku": "PO-WHEY-STRW",
              "barcodeList": ["4006381333931"],
              "prices": [{"sellPrice": 599.0, "currencyCode": "TRY"}],
              "available": true
            }
          ]
        }
      }
    }
  }
  </script>
</head>
<body><h1>Whey Protein 400g</h1></body>
</html>
"""


# ==============================================================================
# FIXTURE 4: Ticimax Storefront (`productDetailModel` unquoted JS object via chompjs)
# ==============================================================================
TICIMAX_JS_HTML = """<!doctype html>
<html lang="tr">
<head>
  <script>
    var productDetailModel = {
      UrunID: 5544,
      UrunAdi: "Pamuklu Nevresim Takımı",
      MarkaAdi: "English Home",
      ParaBirimi: "TRY",
      Varyasyonlar: [
        {VaryasyonID: 11, VaryasyonAdi: "Tek Kişilik", StokKodu: "EH-NEV-TEK", Barkod: "4006381333931", SatisFiyati: 1299.90, StokAdedi: 15},
        {VaryasyonID: 12, VaryasyonAdi: "Çift Kişilik", StokKodu: "EH-NEV-CIFT", Barkod: "8680000000013", SatisFiyati: 1599.90, StokAdedi: 0}
      ]
    };
  </script>
</head>
<body>
  <h1>Pamuklu Nevresim Takımı</h1>
  <img property="og:image" content="https://cdn.ticimax.com/nevresim.jpg" />
  <meta property="og:image" content="https://cdn.ticimax.com/nevresim.jpg" />
  <meta property="og:description" content="%100 Pamuklu Ranforce Nevresim Takımı." />
</body>
</html>
"""


# ==============================================================================
# FIXTURE 5: Price Conflict (HTML/JS says 1.299 TL, JSON-LD says 1.399 TL)
# ==============================================================================
CONFLICTING_PRICE_HTML = """<!doctype html>
<html lang="tr">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "Deri Ceket",
    "sku": "DR-CKT-01",
    "image": "https://store.example.com/jacket.jpg",
    "offers": {
      "@type": "Offer",
      "price": "1399.00",
      "priceCurrency": "TRY",
      "availability": "https://schema.org/InStock"
    }
  }
  </script>
</head>
<body>
  <h1>Deri Ceket</h1>
  <div class="product-price" data-product-price="1299.00">1.299,00 TL</div>
</body>
</html>
"""


# ==============================================================================
# FIXTURE 6: Invalid GTIN Check Digit + Malformed JSON-LD Block
# ==============================================================================
INVALID_GTIN_AND_MALFORMED_LD_HTML = """<!doctype html>
<html lang="en">
<head>
  <script type="application/ld+json">
  { INVALID JSON SYNTAX HERE
  </script>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "Noise Cancelling Headphones",
    "sku": "NC-HP-01",
    "gtin13": "4006381333932",
    "image": "https://store.example.com/hp.jpg",
    "offers": {
      "@type": "AggregateOffer",
      "lowPrice": "199.99",
      "priceCurrency": "USD"
    }
  }
  </script>
</head>
<body><h1>Noise Cancelling Headphones</h1></body>
</html>
"""


# ==============================================================================
# FIXTURE 7: Ambiguous Product Identity (Related Product JSON-LD on same page)
# ==============================================================================
AMBIGUOUS_FOREIGN_PRODUCT_HTML = """<!doctype html>
<html lang="en">
<head>
  <link rel="canonical" href="https://store.example.com/products/main-boots" />
  <script type="application/ld+json">
  [
    {
      "@context": "https://schema.org",
      "@type": "Product",
      "name": "Main Leather Boots",
      "sku": "BOOT-MAIN-01",
      "url": "https://store.example.com/products/main-boots",
      "image": "https://store.example.com/boots.jpg",
      "offers": {"@type": "Offer", "price": "250.00", "priceCurrency": "USD", "availability": "https://schema.org/InStock"}
    },
    {
      "@context": "https://schema.org",
      "@type": "Product",
      "name": "Shoe Care Kit (Upsell)",
      "sku": "CARE-KIT-99",
      "url": "https://store.example.com/products/shoe-care-kit",
      "image": "https://store.example.com/kit.jpg",
      "offers": {"@type": "Offer", "price": "19.00", "priceCurrency": "USD", "availability": "https://schema.org/InStock"}
    }
  ]
  </script>
</head>
<body><h1>Main Leather Boots</h1></body>
</html>
"""


# ==============================================================================
# TESTS
# ==============================================================================
def test_gtin_check_digit_validator():
    # Valid EAN-13 (4006381333931) and valid Turkish prefix EAN-13 (8680000000013)
    assert validate_gtin("4006381333931")["valid"] is True
    assert validate_gtin("4006381333931")["format"] == "GTIN-13"
    assert validate_gtin("8680000000013")["valid"] is True

    # Invalid check digit (last digit 2 instead of 1)
    bad = validate_gtin("4006381333932")
    assert bad["valid"] is False
    assert bad["reason"] == "invalid_check_digit"

    # Reject trivial repeated digits
    assert validate_gtin("0000000000000")["valid"] is False
    assert validate_gtin("1111111111111")["valid"] is False


def test_shopify_compilation_gap_and_fix_compiler():
    url = "https://www.shop.example.com/products/classic-discovery-set"
    report = analyze_pdp(SHOPIFY_HTML_PARTIAL_LD, url, shopify_product_json=SHOPIFY_BACKEND_JSON)

    # 1. Platform & Variant Resolution
    assert report.bundle.platform == "Shopify"
    assert report.entity.jsonld_variant_count == 1
    assert report.entity.total_discovered_variant_count == 3

    # 2. Compilation Gaps Detected
    assert report.gaps["variants"].state == GapState.COMPILATION_GAP
    assert report.gaps["variants"].governance_state == GapState.AUTO_FIX_SAFE
    assert report.gaps["sku"].state == GapState.COMPILATION_GAP
    assert report.gaps["gtin"].state == GapState.COMPILATION_GAP
    assert report.gaps["image_url"].state == GapState.COMPILATION_GAP
    assert report.gaps["shipping_details"].state == GapState.COMPILATION_GAP
    assert report.gaps["return_policy"].state == GapState.COMPILATION_GAP

    # 3. Before vs After Validation
    assert report.fix.before_validation.valid is False  # Relative image URL + blank SKU
    assert report.fix.after_validation.valid is True
    assert report.fix.source_to_output_consistent is True

    # 4. Compiled JSON-LD upgraded to ProductGroup with all 3 variants and valid CDN image
    after_ld = report.fix.jsonld_after
    assert after_ld["@type"] == "ProductGroup"
    assert len(after_ld["hasVariant"]) == 3
    assert after_ld["image"] == "https://cdn.shopify.com/s/files/1/yirga_guatamela_colombia.jpg"
    assert after_ld["hasVariant"][0]["gtin13"] == "8680000000013"
    assert "gtin13" not in after_ld["hasVariant"][1]  # Variant 2 has no barcode -> never invented!

    # 5. CSV Deliverable Generation
    csv_out = render_csv_string(report.fix)
    assert "CS-DISC-01" in csv_out
    assert "CS-DISC-03" in csv_out


def test_ideasoft_microdata_only_to_jsonld():
    url = "https://www.furniture.example.com/urun/ergonomik-koltuk"
    report = analyze_pdp(IDEASOFT_MICRODATA_ONLY_HTML, url)

    assert report.bundle.platform == "IdeaSoft"
    assert report.gaps["product_schema"].state == GapState.COMPILATION_GAP
    assert report.gaps["product_schema"].governance_state == GapState.AUTO_FIX_SAFE
    assert report.gaps["gtin"].state == GapState.COMPILATION_GAP
    assert report.gaps["gtin"].recommended_value == "4006381333931"

    after_ld = report.fix.jsonld_after
    assert after_ld["@type"] == "Product"
    assert after_ld["sku"] == "BLN-ERG-900"
    assert after_ld["gtin13"] == "4006381333931"
    assert after_ld["offers"]["price"] == "4599.00"
    assert report.fix.after_validation.valid is True
    assert report.fix.field_provenance["sku"].source_type == SourceType.MICRODATA


def test_ikas_next_data_extraction():
    url = "https://proteinocean.com/whey-protein"
    report = analyze_pdp(IKAS_NEXT_DATA_HTML, url)

    assert report.bundle.platform == "ikas"
    assert report.entity.total_discovered_variant_count == 2
    assert report.gaps["variants"].state == GapState.COMPILATION_GAP

    # Note: v1 barcode "8682345600001" has an invalid check digit, while v2 "4006381333931" is valid!
    # Ensure our engine only compiles the mathematically valid GTIN and rejects the invalid one.
    compiled_variants = report.fix.jsonld_after["hasVariant"]
    assert len(compiled_variants) == 2
    assert "gtin13" not in compiled_variants[0]
    assert compiled_variants[1]["gtin13"] == "4006381333931"
    assert report.fix.after_validation.valid is True


def test_ticimax_chompjs_product_detail_model():
    url = "https://www.englishhome.com/pamuklu-nevresim"
    report = analyze_pdp(TICIMAX_JS_HTML, url)

    assert report.bundle.platform == "Ticimax"
    assert report.gaps["product_schema"].state == GapState.COMPILATION_GAP
    assert report.entity.total_discovered_variant_count == 2
    assert report.fix.jsonld_after["@type"] == "ProductGroup"
    assert report.fix.jsonld_after["hasVariant"][0]["sku"] == "EH-NEV-TEK"
    assert report.fix.jsonld_after["hasVariant"][0]["offers"]["price"] == "1299.90"
    assert report.fix.jsonld_after["hasVariant"][1]["offers"]["availability"] == "https://schema.org/OutOfStock"
    assert report.fix.after_validation.valid is True


def test_conflicting_price_halts_autofix():
    url = "https://store.example.com/products/deri-ceket"
    report = analyze_pdp(CONFLICTING_PRICE_HTML, url)

    price_gap = report.gaps["price"]
    assert price_gap.state == GapState.CONFLICTING_DATA
    assert price_gap.governance_state == GapState.USER_INPUT_REQUIRED
    assert price_gap.requires_merchant_approval is True
    assert "price" in report.fix.approval_required_fields

    # Also verify GTIN is classified as TRULY_MISSING and never invented
    assert report.gaps["gtin"].state == GapState.TRULY_MISSING
    assert "gtin" in report.fix.truly_missing_fields
    assert "gtin13" not in report.fix.jsonld_after


def test_invalid_gtin_and_malformed_jsonld_detection():
    url = "https://store.example.com/products/headphones"
    report = analyze_pdp(INVALID_GTIN_AND_MALFORMED_LD_HTML, url)

    # 1. Malformed JSON-LD block recorded (no silent failure)
    assert len(report.bundle.malformed_jsonld_blocks) == 1

    # 2. Invalid GTIN checksum caught
    assert report.gaps["gtin"].state == GapState.LOW_CONFIDENCE
    assert report.gaps["gtin"].requires_merchant_approval is True

    # 3. Before validation flags both AggregateOffer and invalid GTIN check digit as ERROR
    rule_ids = {f.rule_id for f in report.fix.before_validation.findings if f.severity == Severity.ERROR}
    assert "merchant-listing-aggregate-offer" in rule_ids
    assert "invalid-gtin-check-digit" in rule_ids


def test_ambiguous_foreign_product_not_merged():
    url = "https://store.example.com/products/main-boots"
    report = analyze_pdp(AMBIGUOUS_FOREIGN_PRODUCT_HTML, url)

    # The upsell product (/products/shoe-care-kit) must be flagged as ambiguous and rejected from merging
    assert len(report.entity.ambiguous_candidates) == 1
    assert "conflicting_canonical_url" in report.entity.ambiguous_candidates[0]
    assert report.entity.jsonld_fields["sku"].normalized_value == "BOOT-MAIN-01"
    assert report.gaps["price"].state == GapState.VALID_PRESENT  # No false conflict with the $19 upsell!


def test_blocked_and_js_shell_classification():
    r_waf = Result(url="https://example.com", status=403, error="blocked")
    assert r_waf.crawl_status == CrawlStatus.BLOCKED_WAF

    r_rob = Result(url="https://example.com", status=0, error="robots")
    assert r_rob.crawl_status == CrawlStatus.BLOCKED_ROBOTS

    r_429 = Result(url="https://example.com", status=429, error="blocked")
    assert r_429.crawl_status == CrawlStatus.RATE_LIMITED_429

    js_shell_html = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'
    rep = analyze_pdp(js_shell_html, "https://spa.example.com/products/1")
    assert rep.bundle.is_js_shell is True
    assert rep.bundle.crawl_status == CrawlStatus.JS_RENDER_REQUIRED


def test_drift_monitoring_baseline_and_regression():
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    url = "https://www.shop.example.com/products/classic-discovery-set"

    # Capture known-good state (using compiled JSON-LD embedded into HTML)
    good_report = analyze_pdp(SHOPIFY_HTML_PARTIAL_LD, url, shopify_product_json=SHOPIFY_BACKEND_JSON)
    good_html = f"""<html><head><script type="application/ld+json">{json.dumps(good_report.fix.jsonld_after)}</script></head><body></body></html>"""

    base_info = capture_baseline(con, good_html, url)
    assert base_info["has_jsonld"] is True
    assert base_info["variant_count"] == 3
    assert base_info["has_gtin"] is True

    # Simulate theme regression back to broken partial JSON-LD (1 variant, no GTIN)
    diff = compare_to_baseline(con, SHOPIFY_HTML_PARTIAL_LD, url)
    assert diff["drift_detected"] is True
    triggered_rules = {f["rule_id"] for f in diff["findings"]}
    assert "VARIANTS_DROPPED" in triggered_rules
    assert "GTIN_REMOVED" in triggered_rules


def test_woocommerce_store_api_compilation_gap():
    wc_html = """<!doctype html>
    <html lang="tr">
    <head><link rel="stylesheet" href="/wp-content/plugins/woocommerce/assets/css/woocommerce.css" /></head>
    <body><h1>Organik Zeytinyağı Seti</h1></body>
    </html>
    """
    wc_api_product = {
        "id": 501,
        "name": "Organik Zeytinyağı Seti",
        "slug": "organik-zeytinyagi-seti",
        "permalink": "https://woo.example.com/urun/organik-zeytinyagi-seti",
        "sku": "WOO-OLIVE-SET",
        "global_unique_id": "4006381333931",
        "description": "<p>Soğuk sıkım erken hasat zeytinyağı.</p>",
        "brands": [{"id": 12, "name": "EgeTarım"}],
        "prices": {
            "price": "125000",
            "regular_price": "140000",
            "sale_price": "125000",
            "currency_code": "TRY",
            "currency_minor_unit": 2,
        },
        "is_in_stock": True,
        "images": [{"id": 1, "src": "https://woo.example.com/wp-content/uploads/olive.jpg"}],
        "variations": [
            {
                "id": 5011,
                "sku": "WOO-OLIVE-500ML",
                "global_unique_id": "4006381333931",
                "price": "125000",
                "is_in_stock": True,
                "attributes": [{"name": "Hacim", "value": "500 ml"}],
            },
            {
                "id": 5012,
                "sku": "WOO-OLIVE-1000ML",
                "global_unique_id": "8680000000013",
                "price": "210000",
                "is_in_stock": True,
                "attributes": [{"name": "Hacim", "value": "1000 ml"}],
            },
        ],
    }

    url = "https://woo.example.com/urun/organik-zeytinyagi-seti"
    report = analyze_pdp(wc_html, url, woocommerce_product_json=wc_api_product)

    assert report.bundle.platform == "WooCommerce"
    assert report.gaps["product_schema"].state == GapState.COMPILATION_GAP
    assert report.gaps["product_schema"].governance_state == GapState.AUTO_FIX_SAFE
    assert report.entity.total_discovered_variant_count == 2

    compiled = report.fix.jsonld_after
    assert compiled["@type"] == "ProductGroup"
    assert compiled["brand"]["name"] == "EgeTarım"
    assert len(compiled["hasVariant"]) == 2
    assert compiled["hasVariant"][0]["sku"] == "WOO-OLIVE-500ML"
    assert compiled["hasVariant"][0]["gtin13"] == "4006381333931"
    assert compiled["hasVariant"][0]["offers"]["price"] == "1250.00"
    assert compiled["hasVariant"][1]["offers"]["price"] == "2100.00"
    assert report.fix.after_validation.valid is True
    assert report.fix.field_provenance["brand"].source_type == SourceType.WOOCOMMERCE_API


def test_ucp_profile_validator():
    valid_payload = json.dumps({
        "ucp": {
            "version": "2026-08-25",
            "supported_versions": {"2026-08-25": {}},
            "services": {
                "dev.ucp.shopping": [
                    {
                        "version": "2026-08-25",
                        "transport": "mcp",
                        "endpoint": "https://store.example.com/api/ucp/mcp",
                    }
                ]
            },
            "capabilities": {
                "dev.ucp.shopping.catalog.search": [
                    {
                        "version": "2026-08-25",
                        "spec": "https://ucp.dev/specs/catalog-search",
                        "schema": "https://ucp.dev/schemas/catalog-search.json",
                    }
                ]
            },
        }
    })
    parsed = parse_ucp_profile(valid_payload)
    assert parsed["valid_json"] is True
    assert parsed["valid_ucp"] is True
    assert parsed["version"] == "2026-08-25"
    assert len(parsed["capabilities"]) == 1

    flat_payload = json.dumps({"merchant": "Store", "capabilities": []})
    flat_parsed = parse_ucp_profile(flat_payload)
    assert flat_parsed["valid_ucp"] is False
    assert "missing-ucp-root" in flat_parsed["issues"]


def test_verify_scan_domain_persists_intelligence_and_playwright_fallback():
    con = db.connect(":memory:")
    db.add_domain(con, "shop.example.com", source="test", region="TR", sector="Coffee", priority=5)
    row = con.execute("SELECT * FROM domains WHERE domain='shop.example.com'").fetchone()

    class MockFetcher:
        def __init__(self):
            self.render_called = 0

        def get(self, url: str, check_robots: bool = True) -> Result:
            if url.endswith("/.well-known/ucp"):
                return Result(url=url, status=404, text="Not Found", final_url=url)
            if "products.json" in url:
                p2 = dict(SHOPIFY_BACKEND_JSON, handle="espresso-blend")
                return Result(
                    url=url,
                    status=200,
                    text=json.dumps({"products": [SHOPIFY_BACKEND_JSON, p2]}),
                    final_url=url,
                )
            if url.endswith("/products/espresso-blend"):
                # Simulate an SPA hydration shell that requires Playwright render_js fallback!
                spa_shell = '<html><head><link href="https://cdn.shopify.com/s/1.css"/></head><body><div id="root"></div></body></html>'
                return Result(url=url, status=200, text=spa_shell, final_url=url)
            if "/products/" in url:
                return Result(url=url, status=200, text=SHOPIFY_HTML_PARTIAL_LD, final_url=url)
            # Homepage
            return Result(
                url=url,
                status=200,
                text='<html><head><script src="https://cdn.shopify.com/s/shop.js"></script></head><body>' + ("RoastCraft " * 50) + "</body></html>",
                final_url="https://www.shop.example.com/",
            )

        def render_js(self, url: str, check_robots: bool = True, timeout_ms: int | None = None) -> Result:
            self.render_called += 1
            return Result(url=url, status=200, text=SHOPIFY_HTML_PARTIAL_LD, final_url=url)

    mf = MockFetcher()
    scan_res = verify.scan_domain(con, mf, row)
    assert scan_res["status"] == "ok"
    assert scan_res["pdp_samples"] == 2
    assert mf.render_called == 1  # Triggered selectively only on the SPA shell PDP!

    # Verify intelligence_json was persisted in SQLite samples table
    samples_rows = con.execute("SELECT * FROM samples WHERE domain='shop.example.com'").fetchall()
    assert len(samples_rows) == 2
    intel = json.loads(samples_rows[0]["intelligence_json"])
    assert intel["gaps"]["variants"]["state"] == "COMPILATION_GAP"
    assert intel["jsonld_after"]["@type"] == "ProductGroup"
    assert len(intel["jsonld_after"]["hasVariant"]) == 3

    # Verify findings table recorded candidate COMPILATION_GAP findings across >=2 PDPs
    f_rows = {r["code"]: r for r in con.execute("SELECT * FROM findings WHERE domain='shop.example.com'").fetchall()}
    assert f_rows["VARIANT_GAP"]["sub_status"] == "COMPILATION_GAP"
    assert f_rows["GTIN_MISSING"]["sub_status"] == "COMPILATION_GAP"


def test_pipeline_cli_stdin_json_bridge():
    import subprocess
    import sys
    from pathlib import Path

    engine_dir = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        [sys.executable, "-m", "ornito.audit.catalog.pipeline", "--url", "https://www.furniture.example.com/urun/ergonomik-koltuk", "--stdin"],
        input=json.dumps({"html": IDEASOFT_MICRODATA_ONLY_HTML}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(engine_dir),
        timeout=30,
    )
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["ok"] is True
    assert out["platform"] == "IdeaSoft"
    assert out["gaps"]["product_schema"]["state"] == "COMPILATION_GAP"
    assert out["fix"]["jsonld_after"]["sku"] == "BLN-ERG-900"
    assert out["fix"]["jsonld_after"]["gtin13"] == "4006381333931"
