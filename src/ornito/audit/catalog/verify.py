"""Scan one domain and update findings under the verification protocol.

Protocol (why nothing here is random):
  1. A claim needs the issue on >= 2 sampled product pages in the same scan   (no single-page claims)
  2. A 'candidate' becomes 'confirmed' only after a second, independent scan >= CONFIRM_AFTER_HOURS later
  3. COMPILATION_GAP is only asserted when the missing value is observable elsewhere on the page/backend;
     otherwise the finding is TRULY_MISSING (merchant must supply it) - we never invent data.
  4. Blocked / robots-disallowed / JS-rendered-only pages produce NO claim ('test edilemedi'), never a negative.
"""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter
from urllib.parse import urljoin, urlparse

from . import config, db, extract, pipeline, ucp
from .fetcher import Fetcher, Result
from .models import GapState

CODES = list(config.FINDING_WEIGHTS)


# ------------------------------------------------------------------ discovery
def _home(f: Fetcher, domain: str) -> Result:
    last = Result(domain, error="network")
    for host in (f"https://{domain}/", f"https://www.{domain}/"):
        r = f.get(host)
        if r.ok and len(r.text) > 500:
            return r
        last = r
        if r.error in ("blocked", "robots", "cooldown"):
            return r
    return last


NON_PHYSICAL_RE = re.compile(
    r"(gift[-_ ]?card|gift[-_ ]?voucher|hediye[-_ ]?ceki|package[-_ ]?protection|shipping[-_ ]?protection|"
    r"routeins|navidium|ecocart|sustainability[-_ ]?coverage|packaging[-_ ]?materials|order[-_ ]?protection)",
    re.I,
)
NON_PDP_PATH_RE = re.compile(
    r"(^/(about|kampanya|blog|iletisim|contact|hakkimizda|gizlilik|kvkk|sss|faq|login|uye|sepet|cart|"
    r"markalar|brands|pages|policies|account|search|etiket|tag|author|news|haber|magazalar|stores)(/|$)|"
    r"^/collections/[^/]+/?$|/products/category/)",
    re.I,
)


def _shopify_samples(f: Fetcher, base: str):
    r = f.get(f"{base}/products.json?limit=250")
    if not (r.ok and r.text.lstrip().startswith("{")):
        return None
    try:
        products = json.loads(r.text).get("products", [])
    except Exception:
        return None
    if not products:
        return None
    real_prods = [
        p for p in products
        if not NON_PHYSICAL_RE.search(f"{p.get('handle','')} {p.get('title','')} {p.get('product_type','')}")
    ] or products
    ranked = sorted(real_prods, key=lambda p: len(p.get("variants") or []), reverse=True)
    picks, seen = [], set()
    cand = [ranked[0], real_prods[len(real_prods) // 2], real_prods[-1]]
    cand += [p for p in real_prods if any(v.get("barcode") for v in (p.get("variants") or []))][:2]
    for p in cand:
        if p["handle"] not in seen and len(picks) < config.MAX_PDP_SAMPLES:
            seen.add(p["handle"])
            vs = p.get("variants") or []
            ex = next((v.get("barcode") for v in vs if v.get("barcode")), "")
            picks.append({
                "url": f"{base}/products/{p['handle']}",
                "raw_product": p,
                "backend": {"variants": len(vs), "barcode": bool(ex), "barcode_example": ex or "",
                            "sku": any(bool(str(v.get("sku") or "").strip()) for v in vs), "source": "shopify_products_json"},
            })
    return {"catalog_size": len(products), "catalog_at_least": len(products) >= 250, "picks": picks}


def _woocommerce_samples(f: Fetcher, base: str):
    """Probe WooCommerce public Store API (`/wp-json/wc/store/v1/products?per_page=20`)."""
    r = f.get(f"{base}/wp-json/wc/store/v1/products?per_page=20")
    if not (r.ok and r.text.lstrip().startswith("[")):
        return None
    try:
        products = json.loads(r.text)
    except Exception:
        return None
    if not isinstance(products, list) or not products:
        return None
    picks = []
    for p in products:
        if not isinstance(p, dict) or len(picks) >= config.MAX_PDP_SAMPLES:
            continue
        u = str(p.get("permalink") or "").strip()
        if not u:
            continue
        vs = p.get("variations") or []
        gtin_val = str(p.get("global_unique_id") or p.get("gtin") or p.get("barcode") or "").strip()
        if not gtin_val and isinstance(vs, list):
            gtin_val = next((str(v.get("global_unique_id") or v.get("gtin") or "").strip() for v in vs if isinstance(v, dict) and (v.get("global_unique_id") or v.get("gtin"))), "")
        has_sku = bool(str(p.get("sku") or "").strip()) or any(bool(str(v.get("sku") or "").strip()) for v in vs if isinstance(v, dict))
        picks.append({
            "url": u,
            "raw_wc_product": p,
            "backend": {
                "variants": max(len(vs), 1),
                "barcode": bool(gtin_val),
                "barcode_example": gtin_val,
                "sku": has_sku,
                "source": "woocommerce_store_api",
            },
        })
    if not picks:
        return None
    return {"catalog_size": len(products), "catalog_at_least": len(products) >= 20, "picks": picks}


def _is_valid_pdp_candidate(u: str) -> bool:
    low = u.lower().split("?")[0]
    if low.endswith((".jpg", ".png", ".webp", ".jpeg", ".gif", ".xml", ".gz", ".pdf", ".svg", ".css", ".js")):
        return False
    path = urlparse(u).path
    if path in ("", "/") or NON_PDP_PATH_RE.search(path):
        return False
    return True


def _generic_samples(f: Fetcher, base: str, home_html: str):
    import html as _html
    urls, size = [], None
    r = f.get(f"{base}/sitemap.xml")
    if r.ok and "<" in r.text[:200]:
        locs = [_html.unescape(u) for u in re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", r.text)]
        prod_maps = [u for u in locs if any(k in u.lower() for k in ("product", "urun"))]
        if prod_maps:
            pr = f.get(prod_maps[0])
            if pr.ok:
                sub_locs = [_html.unescape(u) for u in re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", pr.text)]
                # Handle 2-level sitemap index (e.g. sitemap_products_1.xml -> products_1.xml)
                xml_subs = [u for u in sub_locs if u.lower().split("?")[0].endswith(".xml")]
                if xml_subs and len(xml_subs) == len(sub_locs):
                    pr2 = f.get(xml_subs[0])
                    if pr2.ok:
                        sub_locs = [_html.unescape(u) for u in re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", pr2.text)]
                urls = [u for u in sub_locs if _is_valid_pdp_candidate(u)]
                size = len(urls) * len(prod_maps)
        elif locs and not any(u.lower().split("?")[0].endswith(".xml") for u in locs[:5]):
            urls = [u for u in locs if _is_valid_pdp_candidate(u)]
            size = len(urls)
    urls = [u for u in urls if _is_valid_pdp_candidate(u)]
    # Prefer URLs with strong product patterns if available
    strong = [
        u for u in urls
        if any(k in urlparse(u).path.lower() for k in ("/urun/", "/products/", "/product/", "-p-", "/p-"))
        or re.search(r"[-_]\d{2,}/?$", urlparse(u).path.lower())
    ]
    if len(strong) >= 3:
        urls = strong
    if len(urls) < 3:                                  # fall back to product-looking links on the homepage
        host = urlparse(base).netloc.replace("www.", "")
        from bs4 import BeautifulSoup
        for a in BeautifulSoup(home_html, "html.parser").find_all("a", href=True):
            u = urljoin(base + "/", a["href"])
            p = urlparse(u)
            if p.netloc.replace("www.", "") != host or not _is_valid_pdp_candidate(u):
                continue
            path = p.path.lower()
            if any(k in path for k in ("/urun/", "/products/", "/product/", "-p-")) or re.search(r"[-_]\d{3,}/?$", path):
                urls.append(u)
    urls = list(dict.fromkeys(urls))
    if not urls:
        return None
    step = max(1, len(urls) // config.MAX_PDP_SAMPLES)
    chosen = urls[::step][: config.MAX_PDP_SAMPLES]
    return {"catalog_size": size, "catalog_at_least": False, "picks": [{"url": u, "backend": None} for u in chosen]}


# ------------------------------------------------------------------ per-sample evaluation
def evaluate_sample(
    obs: dict,
    sig: dict,
    backend: dict,
    report: pipeline.PDPAnalysisReport | None = None,
) -> dict[str, str]:
    """-> {code: sub_status} for issues observed on this single page."""
    issues: dict[str, str] = {}
    if not obs.get("has_product"):
        if sig["js_shell"] or sig["schema_apps"]:
            issues["NO_PRODUCT_JSONLD"] = "NEEDS_RENDER_CHECK"
        elif sig["microdata_product"] or (report and report.gaps.get("product_schema") and report.gaps["product_schema"].state == GapState.COMPILATION_GAP):
            issues["NO_PRODUCT_JSONLD"] = "MICRODATA_ONLY" if sig["microdata_product"] else "COMPILATION_GAP"
        else:
            issues["NO_PRODUCT_JSONLD"] = "NOT_PRESENT"
        return issues

    total_back_vars = max(backend.get("variants", 0), report.entity.total_discovered_variant_count if report else 0)
    if total_back_vars > 1 and obs["variants"] < total_back_vars:
        issues["VARIANT_GAP"] = "COMPILATION_GAP"

    if not obs["gtin"]:
        gtin_gap = report.gaps.get("gtin") if report else None
        if backend.get("barcode") or (gtin_gap and gtin_gap.state == GapState.COMPILATION_GAP):
            issues["GTIN_MISSING"] = "COMPILATION_GAP"
        else:
            issues["GTIN_MISSING"] = "TRULY_MISSING"
    elif report:
        gtin_gap = report.gaps.get("gtin")
        if gtin_gap and gtin_gap.state == GapState.LOW_CONFIDENCE and "failed check-digit" in gtin_gap.summary:
            issues["INVALID_GTIN"] = "CHECK_DIGIT_INVALID"

    if report:
        price_gap = report.gaps.get("price")
        if price_gap and price_gap.state == GapState.CONFLICTING_DATA:
            issues["PRICE_CONFLICT"] = "CONFLICTING_DATA"

    if not obs["shipping"]:
        issues["SHIPPING_SCHEMA_MISSING"] = "COMPILATION_GAP" if sig["shipping_text"] else "TRULY_MISSING"
    if not obs["return_policy"]:
        issues["RETURN_POLICY_SCHEMA_MISSING"] = "COMPILATION_GAP" if sig["return_text"] else "TRULY_MISSING"
    if not obs["brand"]:
        brand_gap = report.gaps.get("brand") if report else None
        issues["BRAND_MISSING"] = "COMPILATION_GAP" if (brand_gap and brand_gap.state == GapState.COMPILATION_GAP) else "FIELD_MISSING"
    if obs["sku_blank"] and not backend.get("sku"):
        sku_gap = report.gaps.get("sku") if report else None
        issues["SKU_BLANK"] = "COMPILATION_GAP" if (sku_gap and sku_gap.state == GapState.COMPILATION_GAP) else "FIELD_MISSING"
    if obs["image_bad"]:
        img_gap = report.gaps.get("image_url") if report else None
        issues["IMAGE_URL_BAD"] = "COMPILATION_GAP" if (img_gap and img_gap.state == GapState.COMPILATION_GAP) else "FIELD_MISSING"
    return issues


def aggregate(samples: list[dict]) -> dict[str, dict]:
    """samples: [{'url','fetched_at','sha1','issues','obs','sig','backend'}] -> {code: verdict dict}"""
    n = len(samples)
    out: dict[str, dict] = {}
    for code in CODES:
        hits = [s for s in samples if code in s["issues"]]
        k = len(hits)
        if k == 0:
            out[code] = {"verdict": "absent", "sub": "", "agree": f"0/{n}", "evidence": []}
            continue
        subs = Counter(s["issues"][code] for s in hits)
        sub, c = subs.most_common(1)[0]
        if "TRULY_MISSING" in subs and subs["TRULY_MISSING"] == c:      # ties -> weaker claim
            sub = "TRULY_MISSING"
        if k == n and n >= config.MIN_SAMPLES_FOR_CLAIM:
            verdict = "candidate"
        elif k >= 2 and k / n >= 0.66:
            verdict = "candidate"
        elif n == 1:
            verdict = "low_confidence"
        else:
            verdict = "inconsistent"
        if sub == "NEEDS_RENDER_CHECK":
            verdict = "low_confidence"
        ev = []
        for s in hits[:3]:
            ev.append({
                "url": s["url"], "fetched_at": s["fetched_at"], "sha1": s["sha1"], "sub": s["issues"][code],
                "excerpt": (s["obs"].get("node_excerpt") or "no Product/ProductGroup JSON-LD in static HTML")[:300],
                "backend": {k_: s["backend"].get(k_) for k_ in ("variants", "barcode", "barcode_example", "source")},
                "page_text_hint": {"shipping": s["sig"]["shipping_text"], "return": s["sig"]["return_text"]},
                "ld_variants": s["obs"].get("variants"),
            })
        out[code] = {"verdict": verdict, "sub": sub, "agree": f"{k}/{n}", "evidence": ev}
    return out


# ------------------------------------------------------------------ persistence / state machine
def update_findings(con, domain: str, scan_id: int, verdicts: dict[str, dict]):
    ts = db.iso()
    for code, v in verdicts.items():
        row = con.execute("SELECT * FROM findings WHERE domain=? AND code=?", (domain, code)).fetchone()
        ev = json.dumps(v["evidence"], ensure_ascii=False)
        verdict = v["verdict"]
        if verdict == "absent":
            if row and row["state"] in ("candidate", "confirmed"):
                con.execute("UPDATE findings SET state='resolved', last_seen=?, last_scan_id=?, agree=? WHERE id=?",
                            (ts, scan_id, v["agree"], row["id"]))
            continue
        if row is None:
            state = "candidate" if verdict == "candidate" else verdict
            con.execute(
                "INSERT INTO findings(domain,code,sub_status,state,first_seen,last_seen,last_scan_id,seen_scans,agree,evidence) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (domain, code, v["sub"], state, ts, ts, scan_id, 1, v["agree"], ev))
            continue
        state = row["state"]
        seen = row["seen_scans"]
        first_seen = row["first_seen"]
        if verdict == "candidate":
            age_h = (db.now() - db.parse(row["first_seen"])).total_seconds() / 3600
            if state == "confirmed":
                pass
            elif state in ("candidate",) and row["sub_status"] == v["sub"] and age_h >= config.CONFIRM_AFTER_HOURS:
                state, seen = "confirmed", seen + 1
            elif state in ("low_confidence", "inconsistent", "resolved"):
                state, first_seen, seen = "candidate", ts, 1          # restart the clock
            elif state == "candidate" and row["sub_status"] != v["sub"]:
                first_seen, seen = ts, 1                                # sub-status changed -> restart
        else:
            if state in ("candidate",):
                state = verdict
            # confirmed stays confirmed; an inconsistent rescan is noted in agree/last_seen only
        con.execute("UPDATE findings SET sub_status=?, state=?, first_seen=?, last_seen=?, last_scan_id=?, seen_scans=?, agree=?, evidence=? WHERE id=?",
                    (v["sub"], state, first_seen, ts, scan_id, seen, v["agree"], ev, row["id"]))
    con.commit()


# ------------------------------------------------------------------ public entry
def scan_domain(con, f: Fetcher, row) -> dict:
    domain = row["domain"]
    started = db.iso()
    cur = con.execute("INSERT INTO scans(domain,started_at,status) VALUES(?,?,?)", (domain, started, "running"))
    scan_id = cur.lastrowid
    status, reason, platform, size, pdp_count = "error", "", row["platform"], None, 0

    home = _home(f, domain)
    if not home.ok:
        status = "blocked" if home.error in ("blocked", "robots", "cooldown") else "error"
        reason = home.error or f"http_{home.status}"
    else:
        base = f"{urlparse(home.final_url).scheme}://{urlparse(home.final_url).netloc}"
        platform = extract.detect_platform(home.text)
        ucp_status = None
        if getattr(config, "ENABLE_UCP_CHECK", True):
            try:
                ucp_rep = ucp.check_ucp_opportunity(f, base)
                ucp_status = ucp_rep.get("status", "opportunity")
            except Exception:
                ucp_status = None
        if platform == "Shopify":
            plan = _shopify_samples(f, base)
        elif platform == "WooCommerce":
            plan = _woocommerce_samples(f, base)
        else:
            plan = None
        if plan is None:
            plan = _generic_samples(f, base, home.text)
        if plan is None:
            status, reason = "no_pdp", "no product pages discoverable"
        else:
            size = plan["catalog_size"]
            samples = []
            for pick in plan["picks"]:
                pr = f.get(pick["url"])
                if not pr.ok:
                    if pr.error == "blocked":
                        reason = "blocked_on_pdp"
                    continue
                html = pr.text
                sig = extract.page_signals(html)
                # Selective Playwright Chromium render fallback on SPA shells
                if sig["js_shell"] and getattr(config, "ENABLE_PLAYWRIGHT_FALLBACK", True):
                    rendered = f.render_js(pick["url"])
                    if rendered.ok and len(rendered.text) > len(html):
                        html = rendered.text
                        sig = extract.page_signals(html)
                prods = extract.product_nodes(extract.extract_ld_nodes(html))
                obs = extract.ld_observed(prods)
                backend = pick["backend"] or {**extract.backend_js_signals(html), "source": "page_js"}
                backend.setdefault("sku", False)
                report = pipeline.analyze_pdp(
                    html,
                    pr.final_url,
                    shopify_product_json=pick.get("raw_product"),
                    woocommerce_product_json=pick.get("raw_wc_product"),
                )
                intel_payload = {
                    "gaps": {k: g.model_dump() for k, g in report.gaps.items()},
                    "auto_fix_safe_fields": report.fix.auto_fix_safe_fields,
                    "approval_required_fields": report.fix.approval_required_fields,
                    "truly_missing_fields": report.fix.truly_missing_fields,
                    "jsonld_after": report.fix.jsonld_after,
                    "before_validation": report.fix.before_validation.model_dump(),
                    "after_validation": report.fix.after_validation.model_dump(),
                }
                samples.append({
                    "url": pr.final_url,
                    "fetched_at": db.iso(),
                    "sha1": hashlib.sha1(html.encode("utf-8", "ignore")).hexdigest(),
                    "obs": obs,
                    "sig": sig,
                    "backend": backend,
                    "issues": evaluate_sample(obs, sig, backend, report=report),
                    "intelligence_json": json.dumps(intel_payload, ensure_ascii=False),
                })
            pdp_count = len(samples)
            if not samples:
                status, reason = "no_pdp", reason or "product pages not fetchable"
            else:
                status = "ok"
                for s in samples:
                    con.execute(
                        "INSERT INTO samples(scan_id,domain,url,fetched_at,html_sha1,observed,backend,snippet,intelligence_json) VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            scan_id,
                            domain,
                            s["url"],
                            s["fetched_at"],
                            s["sha1"],
                            json.dumps(s["obs"], ensure_ascii=False),
                            json.dumps(s["backend"], ensure_ascii=False),
                            s["obs"].get("node_excerpt", "")[:300],
                            s["intelligence_json"],
                        ),
                    )
                update_findings(con, domain, scan_id, aggregate(samples))
        if ucp_status:
            con.execute("UPDATE domains SET ucp_status=? WHERE domain=?", (ucp_status, domain))

    con.execute("UPDATE scans SET status=?, reason=?, platform=?, catalog_size=?, pdp_count=? WHERE id=?",
                (status, reason, platform, size, pdp_count, scan_id))
    fs = 0 if status == "ok" else (row["fail_streak"] or 0) + 1
    con.execute("UPDATE domains SET last_status=?, last_scan_at=?, platform=?, catalog_size=COALESCE(?,catalog_size), scan_count=scan_count+1, fail_streak=? WHERE domain=?",
                (status, db.iso(), platform, size, fs, domain))
    con.commit()

    # scheduling
    if status == "ok":
        pending = con.execute("SELECT 1 FROM findings WHERE domain=? AND state='candidate'", (domain,)).fetchone()
        hours = max(config.RESCAN_PENDING_HOURS, config.CONFIRM_AFTER_HOURS + 1) if pending else config.RESCAN_CONFIRMED_DAYS * 24
    elif status == "blocked":
        hours = config.BLOCK_COOLDOWN_H * min(2 ** (fs - 1), 8)
    else:
        hours = config.RESCAN_NO_PDP_DAYS * 24 * min(fs, 4)
    db.schedule(con, domain, hours)
    return {"domain": domain, "status": status, "reason": reason, "platform": platform, "catalog_size": size, "pdp_samples": pdp_count, "next_in_h": hours}
