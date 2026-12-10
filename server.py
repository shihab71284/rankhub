"""Local HTTP server for the Commercial Multi-Client SEO/GEO/AEO Command Center."""

from __future__ import annotations

import json
import os
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import storage
from seo_engine import (
    audit_local_site,
    audit_remote_site,
    check_live_site,
    compare_urls,
    generate_seo_pack,
    get_indexnow_history,
    render_white_label_report,
    run_verification_suite,
    submit_indexnow,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"


class CommandCenterHandler(BaseHTTPRequestHandler):
    """Serves the commercial dashboard UI, White-Label reports, and JSON API endpoints."""

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send_json(self, payload: object, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, html_text: str, status: int = HTTPStatus.OK) -> None:
        body = html_text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_csv(self, csv_text: str, filename: str) -> None:
        body = csv_text.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            html_path = STATIC_DIR / "index.html"
            data = html_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if parsed.path == "/logo.svg":
            svg_path = STATIC_DIR / "logo.svg"
            data = svg_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if parsed.path == "/api/portfolio":
            audits = [audit_local_site(s) for s in storage.list_sites()]
            self._send_json({"sites": audits})
            return

        if parsed.path == "/api/indexnow/history":
            self._send_json({"history": get_indexnow_history()})
            return

        if parsed.path == "/api/outreach":
            qs = parse_qs(parsed.query)
            site_id = qs.get("site_id", [""])[0]
            lead_type = qs.get("lead_type", [""])[0]
            self._send_json({"rows": storage.list_outreach_leads(site_id=site_id, lead_type=lead_type)})
            return

        if parsed.path == "/api/outreach/export.csv":
            qs = parse_qs(parsed.query)
            site_id = qs.get("site_id", [""])[0]
            lead_type = qs.get("lead_type", [""])[0]
            self._send_csv(storage.export_outreach_leads_csv(site_id=site_id, lead_type=lead_type), "outreach_leads.csv")
            return

        if parsed.path == "/api/settings":
            self._send_json({"settings": storage.get_agency_settings()})
            return

        if parsed.path == "/api/audit-history":
            qs = parse_qs(parsed.query)
            site_id = qs.get("site_id", [""])[0].strip()
            if not site_id:
                self._send_json({"error": "site_id query parameter is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                self._send_json({"site_id": site_id, "history": storage.get_audit_history(site_id)})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return

        if parsed.path == "/api/audit-history/export":
            qs = parse_qs(parsed.query)
            site_id = qs.get("site_id", [""])[0].strip()
            if not site_id:
                self._send_json({"error": "site_id query parameter is required"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                csv_data = storage.export_audit_history_csv(site_id)
                self._send_csv(csv_data, f"audit_history_{site_id}.csv")
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return

        if parsed.path.startswith("/api/report/"):
            site_id = parsed.path.removeprefix("/api/report/").strip("/")
            try:
                site = storage.get_site_by_id(site_id)
                audit = storage.get_latest_audit(site_id)
                agency = storage.get_agency_settings()
                self._send_html(render_white_label_report(site, audit, agency))
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return

        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()

            if parsed.path == "/api/sites":
                created = storage.add_site(body)
                self._send_json({"site": audit_local_site(created)}, status=HTTPStatus.CREATED)
                return

            if parsed.path == "/api/remote-audit":
                site_id = body.get("site_id", "")
                if site_id == "all":
                    results = [audit_remote_site(s) for s in storage.list_sites()]
                else:
                    results = [audit_remote_site(storage.get_site_by_id(site_id))]
                self._send_json({"results": results})
                return

            if parsed.path == "/api/compare":
                comparison = compare_urls(body.get("url_a", ""), body.get("url_b", ""))
                self._send_json({"comparison": comparison})
                return

            if parsed.path == "/api/live-check":
                site_id = body.get("site_id", "")
                if site_id == "all":
                    results = [check_live_site(s) for s in storage.list_sites()]
                else:
                    results = [check_live_site(storage.get_site_by_id(site_id))]
                self._send_json({"results": results})
                return

            if parsed.path == "/api/indexnow":
                entry = submit_indexnow(body.get("site_id", ""), body.get("urls", []))
                self._send_json({"entry": entry, "history": get_indexnow_history()})
                return

            if parsed.path == "/api/outreach":
                rows = storage.add_outreach_lead(body)
                self._send_json({"rows": rows})
                return

            if parsed.path == "/api/outreach/import":
                leads = body.get("leads", [])
                if not isinstance(leads, list):
                    self._send_json({"error": "'leads' array is required"}, status=HTTPStatus.BAD_REQUEST)
                    return
                res = storage.bulk_import_outreach_leads(leads)
                self._send_json(res, status=HTTPStatus.CREATED)
                return

            if parsed.path == "/api/outreach/status":
                lead_id = int(body["id"])
                rows = storage.update_outreach_lead_status(lead_id, body["status"])
                self._send_json({"rows": rows})
                return

            if parsed.path == "/api/settings":
                settings = storage.save_agency_settings(body)
                self._send_json({"settings": settings})
                return

            if parsed.path == "/api/verify":
                res = run_verification_suite(body.get("suite", "e2e"))
                self._send_json(res)
                return

            if parsed.path == "/api/generate-seo":
                pack = generate_seo_pack(
                    site_id=body.get("site_id", "shikka"),
                    slug=body.get("slug", ""),
                    title=body.get("title", ""),
                    description=body.get("description", ""),
                    faq_q=body.get("faq_q", ""),
                    faq_a=body.get("faq_a", ""),
                )
                self._send_json(pack)
                return

            self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/sites/"):
            site_id = parsed.path.removeprefix("/api/sites/").strip("/")
            try:
                storage.delete_site(site_id)
                self._send_json({"deleted": site_id})
            except Exception as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return
        self._send_json({"error": "Not found"}, status=HTTPStatus.NOT_FOUND)


def run_server(port: int = 8787, open_browser: bool = True) -> None:
    """Start the command center HTTP server (supports PORT env var for cloud hosts)."""
    storage.init_db()
    env_port = os.environ.get("PORT")
    bind_host = "0.0.0.0" if env_port else "127.0.0.1"
    listen_port = int(env_port) if env_port else port
    server = ThreadingHTTPServer((bind_host, listen_port), CommandCenterHandler)
    url = f"http://{bind_host}:{listen_port}/"
    print(f"Commercial SEO/GEO/AEO Command Center running at {url}")
    if open_browser and not env_port:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    no_browser = "--no-browser" in sys.argv
    run_server(open_browser=not no_browser)
