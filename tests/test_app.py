"""Unit and integration tests for Commercial SEO/GEO/AEO Command Center."""

import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import seo_engine
import storage
from server import CommandCenterHandler


class TestCommercialCommandCenter(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._db_patch = mock.patch.object(storage, "DB_PATH", Path(self._tmp.name) / "test.db")
        self._db_patch.start()
        storage.init_db()

    def tearDown(self):
        self._db_patch.stop()
        self._tmp.cleanup()

    def test_sqlite_seed_and_client_site_crud(self):
        sites = storage.list_sites()
        self.assertEqual(len(sites), 6)
        created = storage.add_site(
            {
                "name": "Acme SaaS",
                "base_url": "https://acme.example.com",
                "niche": "B2B SaaS",
                "indexnow_key": "abc123",
            }
        )
        self.assertEqual(created["domain"], "acme.example.com")
        self.assertEqual(len(storage.list_sites()), 7)
        storage.delete_site(created["id"])
        self.assertEqual(len(storage.list_sites()), 6)

    def test_remote_audit_scoring_100(self):
        site = storage.add_site({"name": "Perfect Site", "base_url": "https://perfect.example.com"})
        sample_html = (
            '<html><head><title>Perfect</title>'
            '<meta name="description" content="Desc" />'
            '<link rel="canonical" href="https://perfect.example.com/" />'
            '<meta property="og:image" content="https://perfect.example.com/og.png" />'
            '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization"}</script>'
            "</head><body></body></html>"
        )
        sample_llms = "# Perfect Site\n\n> Summary of Perfect Site for AI Search engines and crawlers.\n\n- [Home](https://perfect.example.com/)"
        sample_sm = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://perfect.example.com/</loc></url></urlset>'

        def fake_fetch(url: str, timeout: int = 10):
            if url.endswith("/robots.txt"):
                return 200, "User-agent: *\nAllow: /", ""
            if url.endswith("/llms.txt"):
                return 200, sample_llms, ""
            if url.endswith("/sitemap.xml"):
                return 200, sample_sm, ""
            return 200, sample_html, ""

        with mock.patch.object(seo_engine, "_fetch_text", side_effect=fake_fetch):
            audit = seo_engine.audit_remote_site(site)
        self.assertEqual(audit["score"], 100)
        report_html = seo_engine.render_white_label_report(site, audit, storage.get_agency_settings())
        self.assertIn("100 / 100", report_html)
        self.assertIn("Perfect Site", report_html)

    def test_outreach_and_settings_persistence(self):
        rows = storage.add_outreach_lead(
            {
                "site_id": "shikka",
                "Site": "https://example.org",
                "Contact": "editor@example.org",
                "Link": "https://shikka.bd/study-abroad/",
                "Notes": "Study abroad guest post",
            }
        )
        lead_id = rows[0]["id"]
        updated = storage.update_outreach_lead_status(lead_id, "Sent")
        self.assertEqual(updated[0]["Status"], "Sent")

        saved = storage.save_agency_settings({"agency_name": "My Agency Pro"})
        self.assertEqual(saved["agency_name"], "My Agency Pro")

    def test_http_server_endpoints(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), CommandCenterHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(f"http://127.0.0.1:{port}/api/portfolio") as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(len(json.loads(resp.read().decode("utf-8"))["sites"]), 6)

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/sites",
                data=json.dumps({"name": "Client X", "base_url": "https://clientx.example.com"}).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with opener.open(req) as resp:
                self.assertEqual(resp.status, 201)
                site_id = json.loads(resp.read().decode("utf-8"))["site"]["id"]

            del_req = urllib.request.Request(f"http://127.0.0.1:{port}/api/sites/{site_id}", method="DELETE")
            with opener.open(del_req) as resp:
                self.assertEqual(resp.status, 200)
        finally:
            server.shutdown()
            server.server_close()

    def test_deep_onpage_and_broken_links(self):
        site = storage.add_site({"name": "Deep Site", "base_url": "https://deep.example.com"})
        words = " ".join(["keyword"] * 320)
        sample_html = (
            '<html><head><title>Deep</title>'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0" />'
            '<meta name="description" content="Desc" />'
            '<link rel="canonical" href="https://deep.example.com/" />'
            '<meta property="og:image" content="https://deep.example.com/og.png" />'
            '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization"}</script>'
            f'</head><body><h1>Main Heading</h1><p>{words}</p>'
            '<a href="/ok-page">OK</a><a href="/missing-page">Broken</a></body></html>'
        )
        sample_llms = "# Deep Site\n\n> Summary of Deep Site for AI Search engines.\n\n- [Home](https://deep.example.com/)"
        sample_sm = '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://deep.example.com/</loc></url></urlset>'

        def fake_fetch(url: str, timeout: int = 10):
            if url.endswith("/robots.txt"):
                return 200, "User-agent: *\nAllow: /", ""
            if url.endswith("/llms.txt"):
                return 200, sample_llms, ""
            if url.endswith("/sitemap.xml"):
                return 200, sample_sm, ""
            return 200, sample_html, ""

        def fake_live_url(url: str, timeout: int = 8):
            if url.endswith("/missing-page"):
                return {"url": url, "status_code": 404, "ok": False, "error": "HTTP 404"}
            return {"url": url, "status_code": 200, "ok": True, "error": ""}

        with mock.patch.object(seo_engine, "_fetch_text", side_effect=fake_fetch), mock.patch.object(
            seo_engine, "check_live_url", side_effect=fake_live_url
        ):
            audit = seo_engine.audit_remote_site(site)

        metrics = audit["summary"]["onpage_metrics"]
        self.assertEqual(metrics["h1_count"], 1)
        self.assertGreaterEqual(metrics["word_count"], 320)
        self.assertTrue(metrics["has_viewport"])
        self.assertEqual(metrics["broken_links_checked"], 2)
        self.assertEqual(len(metrics["broken_links"]), 1)
        self.assertEqual(metrics["broken_links"][0]["status_code"], 404)

    def test_compare_urls_and_history_csv(self):
        def fake_fetch(url: str, timeout: int = 10):
            if url.startswith("https://alpha.example.com"):
                if url.endswith("/robots.txt"):
                    return 200, "User-agent: *\nAllow: /", ""
                if url.endswith("/llms.txt"):
                    return 200, "# Alpha\n\n> Alpha AI summary for search.\n\n- [Home](https://alpha.example.com/)", ""
                if url.endswith("/sitemap.xml"):
                    return 200, '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://alpha.example.com/</loc></url></urlset>', ""
                return 200, '<html><head><title>A</title><meta name="description" content="d"/><link rel="canonical" href="https://alpha.example.com/"/><meta property="og:image" content="https://alpha.example.com/o.png"/><script type="application/ld+json">{"@type":"Organization"}</script></head><body><h1>Alpha</h1></body></html>', ""
            return 200, "<html><head><title>B</title></head><body></body></html>", ""

        with mock.patch.object(seo_engine, "_fetch_text", side_effect=fake_fetch):
            cmp_res = seo_engine.compare_urls("https://alpha.example.com", "https://beta.example.com")

        self.assertEqual(cmp_res["winner"], "a")
        self.assertGreater(cmp_res["score_diff"], 0)
        self.assertEqual(len(cmp_res["category_comparison"]), 4)

        site = storage.add_site({"name": "Hist Site", "base_url": "https://alpha.example.com"})
        with mock.patch.object(seo_engine, "_fetch_text", side_effect=fake_fetch):
            seo_engine.audit_remote_site(site)
        hist = storage.get_audit_history(site["id"])
        self.assertEqual(len(hist), 1)
        csv_text = storage.export_audit_history_csv(site["id"])
        self.assertIn("id,site_id,checked_at,score", csv_text)
        self.assertIn(site["id"], csv_text)

    def test_new_http_endpoints_and_ui(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), CommandCenterHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(f"http://127.0.0.1:{port}/") as resp:
                html_text = resp.read().decode("utf-8")
                self.assertIn("tab-compare", html_text)
                self.assertIn("geoChecklistCount", html_text)
                self.assertIn("historyCard", html_text)

            with mock.patch.object(seo_engine, "_fetch_text", return_value=(200, "<html><head><title>X</title></head><body></body></html>", "")):
                cmp_req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/compare",
                    data=json.dumps({"url_a": "https://a.example.com", "url_b": "https://b.example.com"}).encode("utf-8"),
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                with opener.open(cmp_req) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(payload["comparison"]["winner"], "tie")

            storage.save_audit_snapshot("shikka", 95, {"home_status": 200, "sitemap_count": 38, "onpage_metrics": {"h1_count": 1, "word_count": 400, "has_viewport": True, "broken_links": []}})
            with opener.open(f"http://127.0.0.1:{port}/api/audit-history?site_id=shikka") as resp:
                self.assertEqual(resp.status, 200)
                hist_data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(hist_data["history"]), 1)

            with opener.open(f"http://127.0.0.1:{port}/api/audit-history/export?site_id=shikka") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("text/csv", resp.headers.get("Content-Type", ""))
                self.assertIn("shikka,20", resp.read().decode("utf-8").replace("\n", ","))

            imp_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/outreach/import",
                data=json.dumps({
                    "leads": [
                        {
                            "site_id": "exporter",
                            "lead_type": "B2B Client",
                            "company": "Bengal Knitwear Ltd",
                            "role": "Commercial Manager",
                            "Contact": "export@bengalknit.example.com",
                            "icp_score": 92,
                            "Link": "https://exporter.bd/customs-duty-calculator",
                            "Notes": "RMG exporter",
                        }
                    ]
                }).encode("utf-8"),
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            with opener.open(imp_req) as resp:
                self.assertEqual(resp.status, 201)
                imp_data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(imp_data["inserted"], 1)
                self.assertTrue(any(r["company"] == "Bengal Knitwear Ltd" for r in imp_data["rows"]))

            with opener.open(f"http://127.0.0.1:{port}/api/outreach/export.csv?lead_type=B2B%20Client") as resp:
                self.assertEqual(resp.status, 200)
                csv_out = resp.read().decode("utf-8")
                self.assertIn("Bengal Knitwear Ltd", csv_out)
                self.assertIn("Commercial Manager", csv_out)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
