# Software Architecture — HanaMedia Email Finder Pro

## 1. Architectural Pattern
The application follows **Clean Architecture** and **Modular Architecture** with strict separation of concerns and a single dependency-injection root ([`ServiceContainer`](../app/services/container.py)):

```mermaid
flowchart TD
    UI["PySide6 Desktop UI (app/ui)"] --> Workers["AsyncTaskRunner / QThreadPool (app/workers)"]
    Workers --> Container["ServiceContainer (app/services)"]
    Container --> Auth["Super Admin Auth & RBAC (app/auth)"]
    Container --> Modules["7 Domain Modules (app/modules)"]
    Container --> Security["SSRF / Keyring / Sanitization (app/security)"]
    Modules --> Repos["SQLAlchemy 2.0 Repositories (app/repositories)"]
    Repos --> DB["SQLite WAL Database (app/database & app/models)"]
    Auth --> RemoteAPI["Official HanaMedia Auth API (HTTPS)"]
```

## 2. Module Responsibilities

| Layer / Package | Path | Responsibility |
|---|---|---|
| Configuration & i18n | `app/config/` | Pydantic `AppSettings`, OS-safe data paths, Vietnamese/English catalog (`I18n`) |
| Core Infrastructure | `app/core/` | Typed exception hierarchy, secret-redacting rotating logger, thread-safe `EventBus` |
| Security Controls | `app/security/` | `SSRFGuard`, DNS-rebinding & redirect validation, OS `CredentialStore`, `AsyncRateLimiter`, CSV/Excel formula neutralization |
| Authentication & RBAC | `app/auth/` | `HanaMediaAuthClient` (Real `Payne2003/hanamedia` Ed25519 + live `HANAREV1` revocation, HanaPower Supabase adapter, REST API), `AuthSessionManager`, server-side action authorization, revocation hooks |
| Persistence & Migrations | `app/database/`, `app/models/`, `migrations/` | SQLAlchemy 2.0 Declarative ORM (`EmailRecord`, `ProxyRecord`, `JobRecord`, `JobErrorLog`, `AuditLogRecord`, `AppSettingRecord`), Alembic migrations |
| Repositories | `app/repositories/` | Strictly parameterized queries for search, filtering, pagination, deduplication, retention purge, and real-time Dashboard aggregations |
| Domain Modules | `app/modules/` | `domain_finder`, `country_finder`, `proxy_manager`, `email_verification`, `job_manager`, `export_manager`, `cloudflare_email`, `audit_logs` |
| Background Workers | `app/workers/` | `AsyncTaskRunner` & `CoroutineWorker` bridging Qt signals with isolated `asyncio` event loops off the GUI thread |
| Desktop UI | `app/ui/` | Modern SaaS Dark/Light QSS `ThemeManager`, custom QPainter charts, Toast/Badge/Sidebar widgets, modal dialogs, and all 11 interactive pages |

## 3. Data Storage Locations
- **Windows:** `%LOCALAPPDATA%\HanaMedia\EmailFinderPro\` (`hanamedia_email_finder.db`, `logs/`, `exports/`)
- **Linux (dev/CI):** `~/.local/share/hanamedia-email-finder-pro/`
- **Secrets:** OS Credential Locker via `keyring` (`service="HanaMediaEmailFinderPro"`). Zero secrets are written to SQLite or packaged inside executables.

## 4. Playwright Optional Dynamic Rendering
- Standard crawling uses `httpx` + `BeautifulSoup4` (`lxml`), keeping the standalone EXE lightweight (~60–90 MB).
- Dynamic rendering via `playwright` (Apache-2.0 license) is implemented as an opt-in fallback in `DomainCrawlerService._fetch_with_optional_playwright`. Chromium (~150 MB) is intentionally not embedded in the default PyInstaller binary to preserve fast startup and small installer footprint; operators requiring JS rendering can install Playwright + Chromium explicitly (`pip install playwright && playwright install chromium`) and enable `HANAMEDIA_ENABLE_PLAYWRIGHT=true`.
