# Security notes — rankhub.site (21 Dec 2026)

## Serving setup (verified from repo)
GitHub Pages via `.github/workflows/pages.yml`, which uploads the `docs/`
folder as the site artifact (`docs/CNAME` = rankhub.site). This change stages
only `docs/.well-known/security.txt`, `.github/dependabot.yml` (github-actions
+ pip) and this note; HTML/menu/sitemap are intentionally untouched.

## Header limitation
GitHub Pages does not allow custom response headers, so HSTS,
X-Content-Type-Options, Referrer-Policy, X-Frame-Options, Permissions-Policy
and a header CSP **cannot** be set while Pages serves the site directly.
Options, in order of effort:
1. Meta tags in each page (`referrer`, CSP meta) — partial: no
   `frame-ancestors`, and `'unsafe-inline'` would be needed for inline
   scripts/styles. (Not done here to avoid clashing with concurrent page work.)
2. Put the domain behind Cloudflare (proxy the DNS record, SSL/TLS mode
   Full), then apply the same settings as taxcalculator.bd: Always Use
   HTTPS, HSTS (12 months, includeSubdomains, preload off initially), and a
   Transform Rule setting nosniff / Referrer-Policy / X-Frame-Options /
   Permissions-Policy / CSP (Report-Only first). This is the recommended fix.
3. Move hosting to Vercel/Render where headers are configurable
   (`render.yaml`/`Procfile` already exist for the backend edition).

## Baseline (live audit, 21 Dec 2026)
No HSTS or other security headers (GitHub Pages default); TLS 1.0 rejected;
`/.env` and `/.git` return 404. `requirements.txt` declares zero external
Python dependencies. No hardcoded secrets found in the fetched files
(`config.py`, workflow, requirements).
