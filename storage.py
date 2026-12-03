"""SQLite persistence layer for the Commercial SEO / GEO / AEO Command Center."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

from config import DATA_DIR, SITES

DB_PATH = DATA_DIR / "command_center.db"
LEGACY_TRACKER_CSV = DATA_DIR / "outreach_tracker.csv"

DEFAULT_AGENCY_SETTINGS = {
    "agency_name": "Shikka & VATX Digital Advisory",
    "agency_tagline": "SEO, GEO & AI Search Readiness Report",
    "agency_email": "vatx.bd@gmail.com",
    "agency_website": "https://vatx.bd",
}


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if missing and seed initial portfolio sites & outreach leads."""
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sites (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                domain TEXT NOT NULL,
                base_url TEXT NOT NULL,
                niche TEXT DEFAULT '',
                indexnow_key TEXT DEFAULT '',
                indexnow_key_file TEXT DEFAULT '',
                repo_dir TEXT DEFAULT '',
                public_dir TEXT DEFAULT '',
                ga4 TEXT DEFAULT '',
                client_email TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT NOT NULL,
                score INTEGER NOT NULL,
                summary_json TEXT NOT NULL,
                checked_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS outreach_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site_id TEXT DEFAULT '',
                date TEXT NOT NULL,
                target_site TEXT NOT NULL,
                contact TEXT DEFAULT '',
                template TEXT DEFAULT 'Guest Post Pitch (Template 1)',
                status TEXT DEFAULT 'Ready to Send',
                target_url TEXT DEFAULT '',
                notes TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS agency_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        site_count = conn.execute("SELECT COUNT(*) FROM sites").fetchone()[0]
        if site_count == 0:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for s in SITES:
                key_val = ""
                kf = Path(s.get("indexnow_key_file", ""))
                if kf.exists():
                    key_val = kf.read_text(encoding="utf-8").strip()
                conn.execute(
                    """
                    INSERT INTO sites (id, name, domain, base_url, niche, indexnow_key, indexnow_key_file, repo_dir, public_dir, ga4, client_email, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        s["id"],
                        s["name"],
                        s["domain"],
                        s["base_url"],
                        s.get("niche", ""),
                        key_val,
                        s.get("indexnow_key_file", ""),
                        s.get("repo_dir", ""),
                        s.get("public_dir", ""),
                        s.get("ga4", ""),
                        "",
                        now,
                    ),
                )

        lead_count = conn.execute("SELECT COUNT(*) FROM outreach_leads").fetchone()[0]
        if lead_count == 0 and LEGACY_TRACKER_CSV.exists():
            with LEGACY_TRACKER_CSV.open("r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    conn.execute(
                        """
                        INSERT INTO outreach_leads (site_id, date, target_site, contact, template, status, target_url, notes)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            "",
                            row.get("Date", datetime.now().strftime("%Y-%m-%d")),
                            row.get("Site", ""),
                            row.get("Contact", ""),
                            row.get("Template", "Guest Post Pitch (Template 1)"),
                            row.get("Status", "Ready to Send"),
                            row.get("Link", ""),
                            row.get("Notes", ""),
                        ),
                    )

        for k, v in DEFAULT_AGENCY_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO agency_settings (key, value) VALUES (?, ?)",
                (k, v),
            )


def list_sites() -> list[dict[str, Any]]:
    """Return all configured sites."""
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM sites ORDER BY created_at ASC, name ASC").fetchall()
        return [dict(r) for r in rows]


def get_site_by_id(site_id: str) -> dict[str, Any]:
    """Fetch a single site by id or raise ValueError."""
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
        if not row:
            raise ValueError(f"Unknown site id: {site_id}")
        return dict(row)


def add_site(payload: dict[str, Any]) -> dict[str, Any]:
    """Create a new remote or local client website."""
    init_db()
    raw_url = payload.get("base_url", "").strip().rstrip("/")
    if not raw_url:
        raise ValueError("Website URL (base_url) is required.")
    if not raw_url.startswith(("http://", "https://")):
        raw_url = "https://" + raw_url
    domain = raw_url.replace("https://", "").replace("http://", "").split("/")[0].lower()
    name = (payload.get("name") or domain).strip()
    base_slug = re.sub(r"[^a-z0-9]+", "-", domain).strip("-") or "site"
    site_id = payload.get("id") or base_slug
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with _connect() as conn:
        existing = conn.execute("SELECT id FROM sites WHERE id = ?", (site_id,)).fetchone()
        if existing:
            site_id = f"{base_slug}-{int(datetime.now().timestamp())}"
        conn.execute(
            """
            INSERT INTO sites (id, name, domain, base_url, niche, indexnow_key, indexnow_key_file, repo_dir, public_dir, ga4, client_email, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                site_id,
                name,
                domain,
                raw_url,
                payload.get("niche", "").strip(),
                payload.get("indexnow_key", "").strip(),
                payload.get("indexnow_key_file", "").strip(),
                payload.get("repo_dir", "").strip(),
                payload.get("public_dir", "").strip(),
                payload.get("ga4", "").strip(),
                payload.get("client_email", "").strip(),
                now,
            ),
        )
    return get_site_by_id(site_id)


def delete_site(site_id: str) -> None:
    """Remove a site and its audit history."""
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM audit_history WHERE site_id = ?", (site_id,))
        cur = conn.execute("DELETE FROM sites WHERE id = ?", (site_id,))
        if cur.rowcount == 0:
            raise ValueError(f"Unknown site id: {site_id}")


def save_audit_snapshot(site_id: str, score: int, summary: dict[str, Any]) -> dict[str, Any]:
    """Persist a remote audit result."""
    init_db()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect() as conn:
        conn.execute(
            "INSERT INTO audit_history (site_id, score, summary_json, checked_at) VALUES (?, ?, ?, ?)",
            (site_id, int(score), json.dumps(summary, ensure_ascii=False), now),
        )
    return {"site_id": site_id, "score": int(score), "summary": summary, "checked_at": now}


def get_latest_audit(site_id: str) -> dict[str, Any] | None:
    """Return latest remote audit snapshot for a site if available."""
    init_db()
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM audit_history WHERE site_id = ? ORDER BY id DESC LIMIT 1",
            (site_id,),
        ).fetchone()
        if not row:
            return None
        return {
            "site_id": row["site_id"],
            "score": row["score"],
            "summary": json.loads(row["summary_json"]),
            "checked_at": row["checked_at"],
        }


def get_audit_history(site_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """Return ordered audit history snapshots for a site (newest first)."""
    get_site_by_id(site_id)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, site_id, score, summary_json, checked_at FROM audit_history WHERE site_id = ? ORDER BY id DESC LIMIT ?",
            (site_id, max(1, min(int(limit), 200))),
        ).fetchall()
    history: list[dict[str, Any]] = []
    for r in rows:
        summary = json.loads(r["summary_json"])
        metrics = summary.get("onpage_metrics", {})
        history.append(
            {
                "id": r["id"],
                "site_id": r["site_id"],
                "score": r["score"],
                "checked_at": r["checked_at"],
                "home_status": summary.get("home_status", 0),
                "sitemap_count": summary.get("sitemap_count", 0),
                "category_scores": summary.get("category_scores", {}),
                "onpage_metrics": metrics,
            }
        )
    return history


def export_audit_history_csv(site_id: str) -> str:
    """Export audit history for a site as a CSV string."""
    rows = get_audit_history(site_id, limit=200)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "site_id",
            "checked_at",
            "score",
            "home_status",
            "sitemap_count",
            "h1_count",
            "word_count",
            "has_viewport",
            "broken_links_count",
        ]
    )
    for row in rows:
        m = row.get("onpage_metrics", {})
        writer.writerow(
            [
                row["id"],
                row["site_id"],
                row["checked_at"],
                row["score"],
                row["home_status"],
                row["sitemap_count"],
                m.get("h1_count", ""),
                m.get("word_count", ""),
                m.get("has_viewport", ""),
                len(m.get("broken_links", [])) if isinstance(m.get("broken_links"), list) else "",
            ]
        )
    return buf.getvalue()


def list_outreach_leads(site_id: str = "") -> list[dict[str, Any]]:
    """Return outreach leads, optionally filtered by site_id."""
    init_db()
    with _connect() as conn:
        if site_id:
            rows = conn.execute(
                "SELECT * FROM outreach_leads WHERE site_id = ? OR site_id = '' ORDER BY id DESC",
                (site_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM outreach_leads ORDER BY id DESC").fetchall()
        return [
            {
                "id": r["id"],
                "site_id": r["site_id"],
                "Date": r["date"],
                "Site": r["target_site"],
                "Contact": r["contact"],
                "Template": r["template"],
                "Status": r["status"],
                "Link": r["target_url"],
                "Notes": r["notes"],
            }
            for r in rows
        ]


def add_outreach_lead(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Insert an outreach lead and return updated list."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO outreach_leads (site_id, date, target_site, contact, template, status, target_url, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row.get("site_id", "").strip(),
                row.get("Date") or datetime.now().strftime("%Y-%m-%d"),
                row.get("Site", "").strip(),
                row.get("Contact", "").strip(),
                row.get("Template", "Guest Post Pitch (Template 1)").strip(),
                row.get("Status", "Ready to Send").strip(),
                row.get("Link", "").strip(),
                row.get("Notes", "").strip(),
            ),
        )
    return list_outreach_leads()


def update_outreach_lead_status(lead_id: int, status: str) -> list[dict[str, Any]]:
    """Update status for an outreach lead by id."""
    init_db()
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE outreach_leads SET status = ? WHERE id = ?",
            (status.strip(), lead_id),
        )
        if cur.rowcount == 0:
            raise ValueError(f"Outreach lead not found: {lead_id}")
    return list_outreach_leads()


def get_agency_settings() -> dict[str, str]:
    """Return white-label agency settings."""
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT key, value FROM agency_settings").fetchall()
        settings = dict(DEFAULT_AGENCY_SETTINGS)
        for r in rows:
            settings[r["key"]] = r["value"]
        return settings


def save_agency_settings(payload: dict[str, Any]) -> dict[str, str]:
    """Update white-label agency settings."""
    init_db()
    with _connect() as conn:
        for k in DEFAULT_AGENCY_SETTINGS:
            if k in payload:
                conn.execute(
                    "INSERT INTO agency_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (k, str(payload[k]).strip()),
                )
    return get_agency_settings()
