# Changelog

All notable changes to **HanaMedia Email Finder Pro** are documented in this file.

## [1.2.0] - 2026-12-08

### Added
- **Cloudflare Bulk Email Generator (`Tạo hàng loạt`) for `xaykenhyoutube.vn`:**
  - New **Tạo hàng loạt (Bulk)** tab in **Cloudflare Email Manager** with configurable Domain (`xaykenhyoutube.vn`), Prefix (`project`), Count (`1–5000`), Start Index, Naming Style (`Số thứ tự`: `project001@xaykenhyoutube.vn` ... `project100@xaykenhyoutube.vn`, or `Tên ngẫu nhiên`: `project_xxxxxxx@xaykenhyoutube.vn`), and Destination Email.
  - **2 generation modes:**
    - **Catch-all Mode (Recommended):** Automatically enables/configures Cloudflare Catch-all forwarding (`PUT /zones/{id}/email/routing/rules/catch_all`) so unlimited addresses route to the verified inbox without hitting Cloudflare's 200 rules/domain limit.
    - **Cloudflare API Mode:** Creates individual per-address forwarding rules via Cloudflare API with automatic 200 rules/domain limit enforcement.
  - Automatic deduplication against both existing Cloudflare rules and local SQLite (`cloudflare_generated_emails` table via Alembic migration `0002_cf_generated`), searchable table with copy/delete, and 3-sheet formula-safe **Excel (`.xlsx`)** export (`Generated Bulk Emails`, `Forwarding Rules`, `Destination Addresses`).

## [1.1.0] - 2026-12-08

### Added
- **Real HanaMedia Super Admin Authentication (`app/auth/hanamedia_license.py`):**
  - Integrated directly with `Payne2003/hanamedia` Ed25519 root trust (`kid=7e4f8d231675`) and auto-configured live HTTPS revocation channel (`https://raw.githubusercontent.com/Payne2003/hanamedia/license-revocations/revoked.txt`).
  - Supports Super Admin `HANA1.*` license keys (`role == "super_admin"` strictly enforced) and root `signing.key` files with mandatory live online `HANAREV1` revocation checks on login, refresh, and sensitive actions.
  - Upgraded `LoginDialog` to support all 3 real modes cleanly, including direct **Supabase Anon Key** entry (stored securely in Windows Credential Vault) for `Payne2003/hanapower` (`system_admin`).
- **Cloudflare Email Manager (`app/modules/cloudflare_email/`, Page #11):**
  - Manages domain **`xaykenhyoutube.vn`** (and any authorized Cloudflare zone) via least-privilege scoped API Tokens stored exclusively in OS Credential Vault (`keyring`).
  - Domain & Email Routing status check + required MX/SPF/TXT DNS inspection.
  - Administrative forwarding email creation, Routing Rules list/enable/disable/delete, Destination Address management, and Email Routing Logs (GraphQL `emailRoutingAdaptive`).
  - Formula-injection-safe Excel (`.xlsx`) export of forwarding addresses, routing rules, and destination addresses.
  - Strictly compliant: manages Cloudflare Email Routing only — never creates Google or YouTube accounts automatically.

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
