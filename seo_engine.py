"""Core SEO, GEO, AEO, IndexNow, Remote Scoring, and White-Label Report utilities."""

from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

import storage
from config import DATA_DIR, PORTFOLIO_ROOT

INDEXNOW_LOG = DATA_DIR / "indexnow_history.json"


def _fetch_text(url: str, timeout: int = 10) -> tuple[int, str, str]:
    """Fetch URL and return (status_code, text_body, error_msg)."""
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "Shikka-Commercial-SEO-Auditor/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(512_000)
            return resp.status, raw.decode("utf-8", errors="ignore"), ""
    except urllib.error.HTTPError as exc:
        return exc.code, "", f"HTTP {exc.code}"
    except Exception as exc:
        return 0, "", str(exc)


def audit_local_site(site: dict[str, Any]) -> dict[str, Any]:
    """Audit site metadata, optional local repo files, and latest remote audit score."""
    pub_str = site.get("public_dir") or ""
    repo_str = site.get("repo_dir") or ""
    pub = Path(pub_str) if pub_str else None
    repo = Path(repo_str) if repo_str else None
    has_local = bool(pub and pub.exists())

    robots_ok = bool(has_local and (pub / "robots.txt").exists())
    llms_ok = bool(has_local and (pub / "llms.txt").exists())
    sitemap_urls: list[str] = []
    html_count = 0
    missing_og: list[str] = []
    missing_canonical: list[str] = []

    if has_local and pub:
        sitemap_path = pub / "sitemap.xml"
        if sitemap_path.exists():
            try:
                tree = ET.parse(sitemap_path)
                ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
                sitemap_urls = [
                    el.text.strip()
                    for el in tree.getroot().findall(f"{ns}url/{ns}loc")
                    if el.text
                ]
            except ET.ParseError:
                sitemap_urls = []

        html_files = [
            p
            for p in pub.rglob("*.html")
            if "node_modules" not in p.parts
            and "build" not in p.parts
            and "subscription-confirmation" not in p.name
            and "every-joule" not in p.parts
        ]
        html_count = len(html_files)
        for p in html_files:
            text = p.read_text(encoding="utf-8", errors="ignore")
            if 'property="og:image"' not in text:
                missing_og.append(str(p.relative_to(pub)))
            if 'rel="canonical"' not in text:
                missing_canonical.append(str(p.relative_to(pub)))

    key_val = (site.get("indexnow_key") or "").strip()
    key_file_str = site.get("indexnow_key_file") or ""
    key_ok = bool(key_val or (key_file_str and Path(key_file_str).exists()))

    git_branch = ""
    git_last_commit = ""
    if repo and (repo / ".git").exists():
        try:
            git_branch = subprocess.check_output(
                ["git", "-C", str(repo), "branch", "--show-current"],
                text=True,
                timeout=5,
            ).strip()
            git_last_commit = subprocess.check_output(
                ["git", "-C", str(repo), "log", "-n", "1", "--oneline"],
                text=True,
                timeout=5,
            ).strip()
        except (subprocess.SubprocessError, OSError):
            pass

    latest_remote = storage.get_latest_audit(site["id"])

    return {
        "id": site["id"],
        "name": site["name"],
        "domain": site["domain"],
        "base_url": site["base_url"],
        "niche": site.get("niche", ""),
        "mode": "local+remote" if has_local else "remote",
        "robots_ok": robots_ok,
        "llms_ok": llms_ok,
        "sitemap_count": len(sitemap_urls),
        "sitemap_sample": sitemap_urls[:20],
        "html_count": html_count,
        "missing_og": missing_og[:5],
        "missing_canonical": missing_canonical[:5],
        "indexnow_key_ok": key_ok,
        "git_branch": git_branch,
        "git_last_commit": git_last_commit,
        "remote_score": latest_remote["score"] if latest_remote else None,
        "remote_checked_at": latest_remote["checked_at"] if latest_remote else None,
    }


def _normalize_base_url(raw_url: str) -> str:
    """Normalize a user-supplied URL to scheme + host (plus optional path), stripping trailing slash."""
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        raise ValueError("URL is required.")
    if not cleaned.startswith(("http://", "https://")):
        cleaned = "https://" + cleaned
    parsed = urlparse(cleaned)
    if not parsed.netloc:
        raise ValueError(f"Invalid URL: {raw_url}")
    return f"{parsed.scheme}://{parsed.netloc}"


def _analyze_deep_onpage(base: str, home_html: str) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Inspect H1 count, visible word count, mobile viewport meta, and sample internal link health."""
    findings: list[dict[str, str]] = []
    h1_matches = re.findall(r"<h1\b[^>]*>.*?</h1>", home_html, re.IGNORECASE | re.DOTALL)
    h1_count = len(h1_matches)

    body_clean = re.sub(r"<(script|style|noscript)\b[^>]*>.*?</\1>", " ", home_html, flags=re.IGNORECASE | re.DOTALL)
    body_clean = re.sub(r"<[^>]+>", " ", body_clean)
    word_count = len(re.findall(r"\S+", body_clean))

    has_viewport = bool(re.search(r'<meta[^>]+name=["\']viewport["\']', home_html, re.IGNORECASE))

    # Extract up to 5 unique same-origin internal links
    base_host = urlparse(base).netloc.lower()
    raw_hrefs = re.findall(r'<a[^>]+href=["\']([^"\']+)["\']', home_html, re.IGNORECASE)
    internal_links: list[str] = []
    seen_links: set[str] = set()
    for href in raw_hrefs:
        h = href.strip()
        if not h or h.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        abs_url = urljoin(f"{base}/", h)
        parsed_link = urlparse(abs_url)
        if parsed_link.scheme in ("http", "https") and parsed_link.netloc.lower() == base_host:
            norm = abs_url.split("#")[0]
            if norm not in seen_links and norm.rstrip("/") != base:
                seen_links.add(norm)
                internal_links.append(norm)
        if len(internal_links) >= 5:
            break

    broken_links: list[dict[str, Any]] = []
    for link in internal_links:
        res = check_live_url(link, timeout=5)
        if not res.get("ok"):
            broken_links.append({"url": link, "status_code": res.get("status_code", 0), "error": res.get("error", "")})

    if h1_count == 1:
        findings.append({"category": "Deep On-Page", "status": "pass", "detail": "Single <h1> heading detected on homepage"})
    elif h1_count == 0:
        findings.append({"category": "Deep On-Page", "status": "warn", "detail": "No <h1> heading found on homepage"})
    else:
        findings.append({"category": "Deep On-Page", "status": "warn", "detail": f"Multiple <h1> tags found ({h1_count}); prefer 1 primary <h1>"})

    if word_count >= 300:
        findings.append({"category": "Deep On-Page", "status": "pass", "detail": f"Substantial visible content ({word_count} words)"})
    else:
        findings.append({"category": "Deep On-Page", "status": "warn", "detail": f"Thin homepage text ({word_count} words; target 300+)"})

    if has_viewport:
        findings.append({"category": "Deep On-Page", "status": "pass", "detail": "Mobile viewport meta tag present"})
    else:
        findings.append({"category": "Deep On-Page", "status": "warn", "detail": "Missing <meta name='viewport'> for mobile responsiveness"})

    if internal_links:
        if not broken_links:
            findings.append({"category": "Deep On-Page", "status": "pass", "detail": f"All {len(internal_links)} sampled internal link(s) returned healthy HTTP status"})
        else:
            findings.append({"category": "Deep On-Page", "status": "fail", "detail": f"{len(broken_links)}/{len(internal_links)} sampled internal link(s) broken"})

    metrics = {
        "h1_count": h1_count,
        "word_count": word_count,
        "has_viewport": has_viewport,
        "broken_links_checked": len(internal_links),
        "broken_links": broken_links,
    }
    return metrics, findings


def _run_live_audit_checks(base_url: str) -> dict[str, Any]:
    """Run live 0-100 SEO, GEO, AEO, and Deep On-Page checks for any public URL."""
    base = _normalize_base_url(base_url)
    home_code, home_html, home_err = _fetch_text(f"{base}/")
    rob_code, rob_txt, _ = _fetch_text(f"{base}/robots.txt")
    llms_code, llms_txt, _ = _fetch_text(f"{base}/llms.txt")
    sm_code, sm_xml, _ = _fetch_text(f"{base}/sitemap.xml")

    tech_pts = 0
    geo_pts = 0
    onpage_pts = 0
    aeo_pts = 0
    findings: list[dict[str, str]] = []

    # 1. Technical & Crawlability (25 pts)
    if 200 <= home_code < 400 and base.startswith("https://"):
        tech_pts += 10
        findings.append({"category": "Technical", "status": "pass", "detail": f"HTTPS homepage reachable (HTTP {home_code})"})
    else:
        findings.append({"category": "Technical", "status": "fail", "detail": f"Homepage/HTTPS issue ({home_err or home_code})"})

    if rob_code == 200:
        blocked_ai = any(
            bot in rob_txt and "Disallow: /" in rob_txt
            for bot in ("GPTBot", "OAI-SearchBot", "PerplexityBot", "ClaudeBot")
        )
        tech_pts += 5
        if not blocked_ai:
            tech_pts += 5
            findings.append({"category": "Technical", "status": "pass", "detail": "robots.txt accessible & allows AI search bots"})
        else:
            findings.append({"category": "Technical", "status": "warn", "detail": "robots.txt may disallow some AI search bots"})
    else:
        findings.append({"category": "Technical", "status": "fail", "detail": "robots.txt missing or unreachable"})

    sm_count = 0
    if sm_code == 200 and "<urlset" in sm_xml:
        try:
            tree = ET.fromstring(sm_xml)
            ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            sm_count = len(tree.findall(f"{ns}url/{ns}loc")) or len(tree.findall("url/loc"))
        except ET.ParseError:
            sm_count = 0
    if sm_count > 0:
        tech_pts += 5
        findings.append({"category": "Technical", "status": "pass", "detail": f"sitemap.xml valid ({sm_count} URLs)"})
    else:
        findings.append({"category": "Technical", "status": "fail", "detail": "sitemap.xml missing, invalid, or empty"})

    # 2. GEO / AI Search Readiness (25 pts)
    if llms_code == 200 and len(llms_txt.strip()) >= 80:
        geo_pts += 15
        if "#" in llms_txt and "http" in llms_txt:
            geo_pts += 10
            findings.append({"category": "GEO", "status": "pass", "detail": "llms.txt present with structured headings and URLs"})
        else:
            geo_pts += 5
            findings.append({"category": "GEO", "status": "warn", "detail": "llms.txt exists but lacks structured Markdown headings/links"})
    else:
        findings.append({"category": "GEO", "status": "fail", "detail": "llms.txt missing or too short for AI Search (ChatGPT/Perplexity)"})

    # 3. On-Page & Social (25 pts)
    has_title = bool(re.search(r"<title[^>]*>.+?</title>", home_html, re.IGNORECASE | re.DOTALL))
    has_desc = bool(re.search(r'name=["\']description["\']', home_html, re.IGNORECASE))
    has_canon = bool(re.search(r'rel=["\']canonical["\']', home_html, re.IGNORECASE))
    has_og = bool(re.search(r'property=["\']og:image["\']', home_html, re.IGNORECASE))
    onpage_pts = (7 if has_title else 0) + (6 if has_desc else 0) + (6 if has_canon else 0) + (6 if has_og else 0)
    missing_onpage = [
        lbl
        for lbl, ok in [("title", has_title), ("meta description", has_desc), ("canonical", has_canon), ("og:image", has_og)]
        if not ok
    ]
    if not missing_onpage:
        findings.append({"category": "On-Page", "status": "pass", "detail": "Title, meta description, canonical, and og:image all present"})
    else:
        findings.append({"category": "On-Page", "status": "warn", "detail": f"Missing on homepage: {', '.join(missing_onpage)}"})

    # 4. Structured Data / AEO (25 pts)
    ld_blocks = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        home_html,
        re.IGNORECASE | re.DOTALL,
    )
    valid_ld = False
    for blk in ld_blocks:
        try:
            json.loads(blk.strip())
            valid_ld = True
            break
        except json.JSONDecodeError:
            continue
    if valid_ld:
        aeo_pts = 25
        findings.append({"category": "AEO/Schema", "status": "pass", "detail": f"Valid Schema.org JSON-LD detected ({len(ld_blocks)} block(s))"})
    else:
        findings.append({"category": "AEO/Schema", "status": "fail", "detail": "No valid Schema.org JSON-LD found on homepage"})

    # 5. Deep On-Page Diagnostics (informational metrics + findings)
    onpage_metrics, deep_findings = _analyze_deep_onpage(base, home_html)
    findings.extend(deep_findings)

    score = tech_pts + geo_pts + onpage_pts + aeo_pts
    return {
        "url": base,
        "score": score,
        "category_scores": {
            "Technical": tech_pts,
            "GEO": geo_pts,
            "On-Page": onpage_pts,
            "AEO/Schema": aeo_pts,
        },
        "home_status": home_code,
        "sitemap_count": sm_count,
        "onpage_metrics": onpage_metrics,
        "findings": findings,
    }


def audit_remote_site(site: dict[str, Any]) -> dict[str, Any]:
    """Run a live 0-100 SEO, GEO, and AEO audit against a registered website and persist snapshot."""
    summary = _run_live_audit_checks(site["base_url"])
    return storage.save_audit_snapshot(site["id"], summary["score"], summary)


def compare_urls(url_a: str, url_b: str) -> dict[str, Any]:
    """Run a head-to-head SEO, GEO, AEO, and Deep On-Page comparison between two arbitrary URLs."""
    site_a = _run_live_audit_checks(url_a)
    site_b = _run_live_audit_checks(url_b)

    score_a = site_a["score"]
    score_b = site_b["score"]
    if score_a > score_b:
        winner = "a"
    elif score_b > score_a:
        winner = "b"
    else:
        winner = "tie"

    category_comparison: list[dict[str, Any]] = []
    gaps: list[str] = []
    for cat in ("Technical", "GEO", "On-Page", "AEO/Schema"):
        pts_a = site_a["category_scores"][cat]
        pts_b = site_b["category_scores"][cat]
        cat_winner = "a" if pts_a > pts_b else ("b" if pts_b > pts_a else "tie")
        category_comparison.append(
            {
                "category": cat,
                "max_score": 25,
                "score_a": pts_a,
                "score_b": pts_b,
                "winner": cat_winner,
            }
        )
        if pts_a > pts_b:
            gaps.append(f"{site_a['url']} leads in {cat} ({pts_a}/25 vs {pts_b}/25)")
        elif pts_b > pts_a:
            gaps.append(f"{site_b['url']} leads in {cat} ({pts_b}/25 vs {pts_a}/25)")

    return {
        "site_a": site_a,
        "site_b": site_b,
        "winner": winner,
        "score_diff": abs(score_a - score_b),
        "category_comparison": category_comparison,
        "gaps": gaps,
    }


def render_white_label_report(site: dict[str, Any], audit: dict[str, Any] | None, agency: dict[str, str]) -> str:
    """Render a printable White-Label HTML/PDF Client SEO & GEO Audit Report."""
    if audit is None:
        audit = audit_remote_site(site)

    score = audit["score"]
    summary = audit["summary"]
    findings = summary.get("findings", [])
    rows_html = "".join(
        f"<tr><td><strong>{html.escape(f['category'])}</strong></td>"
        f"<td><span class='pill {html.escape(f['status'])}'>{html.escape(f['status'].upper())}</span></td>"
        f"<td>{html.escape(f['detail'])}</td></tr>"
        for f in findings
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>SEO & GEO Audit Report — {html.escape(site['name'])}</title>
  <style>
    body {{ font-family: 'Segoe UI', system-ui, sans-serif; color: #0f172a; margin: 2rem auto; max-width: 860px; padding: 0 1.25rem; line-height: 1.6; }}
    .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #0f172a; padding-bottom: 1rem; margin-bottom: 1.5rem; }}
    .score-box {{ background: #ecfdf5; border: 2px solid #10b981; border-radius: 12px; padding: 1.25rem; text-align: center; margin-bottom: 1.5rem; }}
    .score-num {{ font-size: 2.5rem; font-weight: 800; color: #065f46; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 0.7rem; text-align: left; font-size: 0.92rem; }}
    th {{ background: #f1f5f9; }}
    .pill {{ padding: 0.2rem 0.55rem; border-radius: 999px; font-size: 0.75rem; font-weight: 700; }}
    .pass {{ background: #dcfce7; color: #166534; }}
    .warn {{ background: #fef3c7; color: #92400e; }}
    .fail {{ background: #fee2e2; color: #991b1b; }}
    .print-btn {{ background: #0f172a; color: #fff; border: none; padding: 0.6rem 1.1rem; border-radius: 8px; cursor: pointer; font-weight: 700; }}
    @media print {{ .print-btn {{ display: none; }} }}
  </style>
</head>
<body>
  <div class="header">
    <div>
      <h1 style="margin:0;">{html.escape(agency.get('agency_name', 'Digital Advisory'))}</h1>
      <div style="color:#475569;">{html.escape(agency.get('agency_tagline', 'SEO, GEO & AI Search Readiness Report'))}</div>
    </div>
    <button class="print-btn" onclick="window.print()">Print / Save as PDF</button>
  </div>
  <p><strong>Client Website:</strong> {html.escape(site['name'])} ({html.escape(site['base_url'])})<br>
     <strong>Niche:</strong> {html.escape(site.get('niche') or 'General')}<br>
     <strong>Audit Timestamp:</strong> {html.escape(audit.get('checked_at', ''))}</p>
  <div class="score-box">
    <div class="score-num">{score} / 100</div>
    <div>Overall SEO, GEO &amp; AEO Readiness Score</div>
  </div>
  <h2>Diagnostic Findings</h2>
  <table>
    <thead><tr><th>Category</th><th>Status</th><th>Details</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
  <p style="margin-top:2rem; color:#64748b; font-size:0.85rem;">
    Prepared by {html.escape(agency.get('agency_name', ''))} &middot; {html.escape(agency.get('agency_email', ''))} &middot; {html.escape(agency.get('agency_website', ''))}
  </p>
</body>
</html>"""


def check_live_url(url: str, timeout: int = 8) -> dict[str, Any]:
    """Check live HTTP status of a URL using HEAD with GET fallback."""
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "Shikka-Portfolio-SEO-Monitor/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"url": url, "status": resp.status, "ok": 200 <= resp.status < 400, "error": ""}
    except urllib.error.HTTPError as exc:
        if exc.code == 405:
            code, _, err = _fetch_text(url, timeout=timeout)
            return {"url": url, "status": code, "ok": 200 <= code < 400, "error": err}
        return {"url": url, "status": exc.code, "ok": False, "error": f"HTTP {exc.code}"}
    except Exception as exc:
        return {"url": url, "status": 0, "ok": False, "error": str(exc)}


def check_live_site(site: dict[str, Any]) -> dict[str, Any]:
    """Check live homepage, sitemap.xml, robots.txt, and llms.txt for a site."""
    base = site["base_url"].rstrip("/")
    targets = [f"{base}/", f"{base}/sitemap.xml", f"{base}/robots.txt", f"{base}/llms.txt"]
    results = [check_live_url(u) for u in targets]
    return {"id": site["id"], "domain": site["domain"], "checks": results}


def submit_indexnow(site_id: str, urls: list[str]) -> dict[str, Any]:
    """Submit URLs to IndexNow API using DB indexnow_key or local key file."""
    site = storage.get_site_by_id(site_id)
    key = (site.get("indexnow_key") or "").strip()
    if not key and site.get("indexnow_key_file"):
        kf = Path(site["indexnow_key_file"])
        if kf.exists():
            key = kf.read_text(encoding="utf-8").strip()
    if not key:
        raise ValueError(f"IndexNow key not configured for {site['domain']}.")

    clean_urls = [u.strip() for u in urls if u.strip()]
    if not clean_urls:
        raise ValueError("At least one URL is required.")

    payload = json.dumps(
        {
            "host": site["domain"],
            "key": key,
            "keyLocation": f"{site['base_url']}/{key}.txt",
            "urlList": clean_urls,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    status_code = 0
    error_msg = ""
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status_code = resp.status
    except urllib.error.HTTPError as exc:
        status_code = exc.code
        error_msg = exc.reason or str(exc)
    except Exception as exc:
        error_msg = str(exc)

    entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "site_id": site_id,
        "domain": site["domain"],
        "url_count": len(clean_urls),
        "urls": clean_urls,
        "status_code": status_code,
        "ok": status_code in (200, 202),
        "error": error_msg,
    }
    _append_indexnow_log(entry)
    return entry


def _append_indexnow_log(entry: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    history = get_indexnow_history()
    history.insert(0, entry)
    INDEXNOW_LOG.write_text(json.dumps(history[:50], indent=2), encoding="utf-8")


def get_indexnow_history() -> list[dict[str, Any]]:
    """Return recent IndexNow submissions."""
    if not INDEXNOW_LOG.exists():
        return []
    try:
        return json.loads(INDEXNOW_LOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def run_verification_suite(suite: str) -> dict[str, Any]:
    """Run one of the portfolio verification scripts and return output."""
    if suite == "e2e":
        cmd = ["python", str(PORTFOLIO_ROOT / "tests" / "e2e_runner.py")]
        cwd = PORTFOLIO_ROOT
    elif suite == "shikka_aeo":
        cmd = ["python", str(PORTFOLIO_ROOT / "shikka.bd3D" / "scripts" / "verify_aeo_crawlability.py")]
        cwd = PORTFOLIO_ROOT / "shikka.bd3D"
    else:
        raise ValueError(f"Unsupported verification suite: {suite}")

    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=60)
    return {
        "suite": suite,
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
        "output": (proc.stdout + "\n" + proc.stderr).strip(),
    }


def generate_seo_pack(
    site_id: str,
    slug: str,
    title: str,
    description: str,
    faq_q: str,
    faq_a: str,
) -> dict[str, str]:
    """Generate Schema.org JSON-LD, sitemap <url>, and llms.txt entry for a new page."""
    site = storage.get_site_by_id(site_id)
    clean_slug = slug.strip().strip("/")
    url = f"{site['base_url']}/{clean_slug}/" if clean_slug else f"{site['base_url']}/"
    today = datetime.now().strftime("%Y-%m-%d")

    schema = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Article",
                "headline": title,
                "description": description,
                "mainEntityOfPage": url,
                "datePublished": today,
                "dateModified": today,
                "publisher": {"@type": "Organization", "name": site["name"], "url": site["base_url"]},
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": faq_q or title,
                        "acceptedAnswer": {"@type": "Answer", "text": faq_a or description},
                    }
                ],
            },
        ],
    }

    head_snippet = (
        f'<title>{title} | {site["name"]}</title>\n'
        f'<meta name="description" content="{description}" />\n'
        f'<link rel="canonical" href="{url}" />\n'
        f'<meta property="og:title" content="{title}" />\n'
        f'<meta property="og:description" content="{description}" />\n'
        f'<meta property="og:url" content="{url}" />\n'
        f'<script type="application/ld+json">\n{json.dumps(schema, ensure_ascii=False, indent=2)}\n</script>'
    )
    sitemap_snippet = (
        f"  <url>\n"
        f"    <loc>{url}</loc>\n"
        f"    <lastmod>{today}</lastmod>\n"
        f"    <changefreq>monthly</changefreq>\n"
        f"    <priority>0.90</priority>\n"
        f"  </url>"
    )
    llms_snippet = f"- [{title}]({url}): {description}"

    return {
        "url": url,
        "head_snippet": head_snippet,
        "sitemap_snippet": sitemap_snippet,
        "llms_snippet": llms_snippet,
    }
