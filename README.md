# RankPulse Hub — Commercial SEO, GEO & AEO Command Center

A zero-dependency Python + SQLite multi-client SEO, GEO (`llms.txt` / AI Search), and AEO (Schema.org) Command Center with:

- **Multi-Client Website Registry** (works for any public URL or local repo)
- **Live 0–100 SEO / GEO / AEO Scorer** (Technical, AI Search, On-Page, Deep H1/Words/Broken-Links, Schema.org)
- **Head-to-Head Competitor Comparison** (`POST /api/compare`)
- **Audit History Trends & CSV Export**
- **One-Click IndexNow Submitter** (Bing / Yandex / ChatGPT Search)
- **Outreach & Backlink CRM** with pitch generator
- **White-Label Client Audit Reports** (printable HTML/PDF)

## 1. Run Locally (Full Python + SQLite Edition)
```bash
python server.py
```
Or double-click `start.bat` on Windows (`http://127.0.0.1:8787/`).

## 2. Deploy Full Backend (Render / Railway / VPS)
Includes `render.yaml` and `Procfile` (`web: python server.py --no-browser`).

## 3. GitHub Pages Static Edition (`docs/`)
`docs/index.html` provides a standalone browser edition (persisted in `localStorage`) deployed via `.github/workflows/pages.yml`.
