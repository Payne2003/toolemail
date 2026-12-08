# Changelog

All notable changes to **HanaMedia Email Finder Pro** are documented in this file.

## [1.0.0] - 2026-12-08

### Added
- Clean & modular desktop architecture built on Python 3.12, PySide6 6.8, SQLAlchemy 2.0 (SQLite WAL), HTTPX, BeautifulSoup4, dnspython, email-validator, openpyxl, Pydantic v2, and keyring.
- **Super Admin Authentication (`app/auth/`):** Official HanaMedia Auth REST API client + optional HanaPower Supabase adapter with strict HTTPS/TLS verification, server-side `SUPER_ADMIN` RBAC enforcement, periodic revocation heartbeat, and zero offline bypass.
- **Security Layer (`app/security/`):** SSRF & DNS-rebinding guard blocking private/loopback/link-local/cloud-metadata IPs and unsafe redirects, OS keyring credential vault, automatic log secret redaction, and CSV/Excel formula-injection protection.
- **Domain Email Finder (`app/modules/domain_finder/`):** Manual/TXT/CSV/XLSX target import, Contact/About/Support/Footer crawling, B2B prefix ranking, `robots.txt` compliance, rate/depth/page limits, and optional Playwright dynamic page rendering.
- **Country Email Finder (`app/modules/country_finder/`):** Priority markets (`US`, `CA`, `GB`, `AU`, `DE`, `FR`, `VN`), complete 50 U.S. states catalog, address-verified country filtering, and licensed directory API support.
- **Proxy Manager (`app/modules/proxy_manager/`):** HTTP/HTTPS/SOCKS5 parser (TXT/CSV/manual), health/geolocation checks, keyring password storage, and fail-closed US proxy enforcement.
- **Email Verification (`app/modules/email_verification/`):** Syntax, normalization, dedup, disposable detection, DNS/MX technical check, and optional licensed verification API hook.
- **Job Manager (`app/modules/job_manager/`):** Non-blocking background execution, Pause/Resume/Cancel/Stop/Retry, duplicate prevention, checkpoint persistence, crash recovery, and auth-revocation auto-stop.
- **Export Manager (`app/modules/export_manager/`):** Styled `.xlsx`, `.csv`, `.txt`, `.json` exports with 7 filter scopes and formula-injection guards.
- **Modern SaaS Desktop UI (`app/ui/`):** 10 integrated views, Dark & Light themes, Vietnamese & English localization, live Dashboard KPIs and charts.
- **Packaging & CI/CD:** `HanaMediaEmailFinder.spec` (PyInstaller Portable + Onedir), `installer/HanaMediaEmailFinder.iss` (Inno Setup 6), Windows batch scripts, and GitHub Actions CI & Windows Release workflows.
