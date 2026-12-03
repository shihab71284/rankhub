"""Site registry and configuration for the Portfolio SEO/GEO/AEO Command Center."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PORTFOLIO_ROOT = Path(r"C:\Users\user\teamwork_projects\shikka_gotax_seo")

SITES = [
    {
        "id": "shikka",
        "name": "Shikka.bd",
        "domain": "shikka.bd",
        "base_url": "https://shikka.bd",
        "repo_dir": str(PORTFOLIO_ROOT / "shikka.bd3D"),
        "public_dir": str(PORTFOLIO_ROOT / "shikka.bd3D" / "public"),
        "indexnow_key_file": str(PORTFOLIO_ROOT / "shikka.bd3D" / "public" / "bfe30f7ad492ab32a565313f6d87ca20.txt"),
        "ga4": "G-0EK8366PBC",
        "niche": "Education & Admission (BD)",
    },
    {
        "id": "vatx",
        "name": "VATX.BD",
        "domain": "vatx.bd",
        "base_url": "https://vatx.bd",
        "repo_dir": str(PORTFOLIO_ROOT / "vatx2026"),
        "public_dir": str(PORTFOLIO_ROOT / "vatx2026" / "public"),
        "indexnow_key_file": str(PORTFOLIO_ROOT / "vatx2026" / "public" / "7a0984c42b0854c3979b97acecb33c3e.txt"),
        "ga4": "G-M5NGB5BX67",
        "niche": "VAT, Tax & Salary Challan (BD)",
    },
    {
        "id": "gotax",
        "name": "GoTax.SI",
        "domain": "gotax.si",
        "base_url": "https://gotax.si",
        "repo_dir": str(PORTFOLIO_ROOT / "gotax.si2"),
        "public_dir": str(PORTFOLIO_ROOT / "gotax.si2"),
        "indexnow_key_file": str(PORTFOLIO_ROOT / "gotax.si2" / "aad219e58945b645263adfb0ac17290e.txt"),
        "ga4": "G-EWEL5GNQY6",
        "niche": "US IRS Notice Decoder (Global)",
    },
    {
        "id": "taxcalculator",
        "name": "TaxCalculator.bd",
        "domain": "taxcalculator.bd",
        "base_url": "https://taxcalculator.bd",
        "repo_dir": str(PORTFOLIO_ROOT / "taxcalculator"),
        "public_dir": str(PORTFOLIO_ROOT / "taxcalculator"),
        "indexnow_key_file": str(PORTFOLIO_ROOT / "taxcalculator" / "2339e94312785e263ba66188e6af9472.txt"),
        "ga4": "G-9Y1KYNRC3R",
        "niche": "Bangladesh Customs & TTI",
    },
    {
        "id": "exporter",
        "name": "Exporter.bd",
        "domain": "exporter.bd",
        "base_url": "https://exporter.bd",
        "repo_dir": str(PORTFOLIO_ROOT / "exporter"),
        "public_dir": str(PORTFOLIO_ROOT / "exporter" / "public"),
        "indexnow_key_file": str(PORTFOLIO_ROOT / "exporter" / "public" / "e36e40f0e8d007222e76b2286d52083d.txt"),
        "ga4": "",
        "niche": "B2B Export Directory & RFQ (BD)",
    },
    {
        "id": "psr",
        "name": "PSR.BD",
        "domain": "psr.bd",
        "base_url": "https://psr.bd",
        "repo_dir": str(PORTFOLIO_ROOT / "psr.bd2"),
        "public_dir": str(PORTFOLIO_ROOT / "psr.bd2" / "public"),
        "indexnow_key_file": str(PORTFOLIO_ROOT / "psr.bd2" / "public" / "4b6f73b217050278194f707360e61f7c.txt"),
        "ga4": "",
        "niche": "Tax Chamber & Income Tax Act 2023",
    },
]
