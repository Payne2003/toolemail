# HanaMedia Email Finder Pro (`v1.2.0`)

Enterprise B2B contact discovery, technical email quality verification, proxy management, **Cloudflare Email Routing & Bulk Email Generator (`xaykenhyoutube.vn`)**, and Excel export desktop application built with **Python 3.12** and **PySide6**, exclusively restricted to **HanaMedia Super Admin** accounts.

> **Access Control Notice:** Auto-configured to HanaMedia's live HTTPS Ed25519 verification channel (`Payne2003/hanamedia` `license-revocations/revoked.txt`, root key `kid=7e4f8d231675`), plus native support for **HanaPower Supabase (`system_admin`)** and **HanaMedia Official Auth REST API (`SUPER_ADMIN`)**. Non-Super-Admin roles and offline bypasses are strictly denied.

## Core Capabilities

- **Real HanaMedia Super Admin Auth & RBAC:** Pre-configured live HTTPS Ed25519 verification (`HANA1.*` Super Admin key or root `signing.key` + live signed `HANAREV1` revocation check), HanaPower Supabase Auth with OS-vaulted Anon Key, and REST Auth API with token refresh and instant job halt upon revocation.
- **Cloudflare Email Manager & Bulk Generator (`xaykenhyoutube.vn`):** Least-privilege scoped Cloudflare API Token stored exclusively in Windows Credential Vault (`keyring`), **Bulk Generator (`Tạo hàng loạt`)** supporting both **Catch-all** (no 200-rule limit) and **Cloudflare API** (individual rules, max 200/domain) with Sequential (`project001`..`project100`) & Random naming, automatic deduplication, SQLite persistence, routing/destination/DNS/log management, and 3-sheet formula-safe Excel `.xlsx` export. Never automates Google or YouTube account creation.
- **Domain Email Finder:** Manual single/multi-domain & website input plus TXT/CSV/XLSX import; crawls permitted pages (Home, Contact, About, Support, Footer) with SSRF/DNS-rebinding protection, `robots.txt` compliance, bounded depth/pages/rate limits, and B2B prefix prioritization (`info@`, `contact@`, `support@`, `sales@`, `business@`, `marketing@`, `office@`, `service@`).
- **Country Email Finder:** Priority countries (`US`, `CA`, `GB`, `AU`, `DE`, `FR`, `VN`), all **50 U.S. states**, major cities, industries, and business categories. Queries configured official/licensed directory APIs and verifies country strictly from business address metadata — never inferred from proxy IP or email TLD.
- **Proxy Manager:** HTTP, HTTPS, and SOCKS5 support with username/password credentials stored exclusively in Windows Credential Vault (`keyring`, never plaintext in SQLite or logs). Health/geo checks report `ONLINE`, `OFFLINE`, `TIMEOUT`, `AUTH FAILED`, and `UNKNOWN LOCATION`. Strict fail-closed US proxy enforcement halts tasks safely without falling back to the real IP.
- **Email Verification:** Syntax validation (`email-validator`), normalization, duplicate detection, business vs. disposable domain classification, non-intrusive DNS/MX inspection (`dnspython`), and optional licensed verification provider API integration. Explicitly distinguishes `MX AVAILABLE` from guaranteed mailbox existence and never sends unauthorized probe emails.
- **Job Manager:** Background QThreadPool + asyncio execution with Create, Start, Pause, Resume, Cancel, Stop, transient retry, duplicate active job prevention, persistent checkpoints, crash recovery (`RUNNING` -> `PAUSED`), and clean worker shutdown.
- **Email Database & Export Manager:** Indexed SQLite (WAL mode) with unique normalized email constraint, search, multi-filter, sort, pagination, deduplication, and retention cleanup. Exports to styled **Excel (`.xlsx`)**, **CSV**, **TXT**, and **JSON** with automatic **CSV/Excel formula-injection neutralization**.
- **Modern SaaS Desktop UI (PySide6):** Dark/Light themes, Vietnamese & English localization, collapsible 10-section sidebar, live Dashboard with 10 KPIs and Country/Time-series charts, loading/empty/error states, toast notifications, and status badges.

## Quick Start (Development)

```bash
# Windows
setup.bat
copy .env.example .env
# Set HANAMEDIA_AUTH_API_URL=https://<your-hanamedia-auth-api> in .env
run_dev.bat

# Run lint, security scan, and full test suite
test.bat
```

## Documentation

- [Architecture Guide](docs/ARCHITECTURE.md)
- [Installation & Packaging Guide](docs/INSTALLATION.md)
- [User Guide](docs/USER_GUIDE.md)
- [HanaMedia Auth & External API Integration](docs/API_INTEGRATION.md)
- [Security Policy & Threat Controls](SECURITY.md)
- [Changelog](CHANGELOG.md)
- [Build Report](docs/BUILD_REPORT.md)
- [Test Report](docs/TEST_REPORT.md)
