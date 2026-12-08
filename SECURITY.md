# Security Policy — HanaMedia Email Finder Pro

## 1. Access Control & Super Admin Enforcement
- **Server-Side RBAC Only:** Access is restricted exclusively to active `SUPER_ADMIN` accounts verified by the official HanaMedia Authentication API (`GET /api/v1/auth/me` and `POST /api/v1/auth/authorize`) or configured HanaPower Supabase `get_my_context()` (`system_admin` / `super_admin`).
- **Denied Roles:** `ADMIN`, `MANAGER`, `LEADER`, `STAFF`, `USER`, `GUEST`, and inactive/suspended accounts are unconditionally rejected.
- **No Offline Bypass & No Hardcoded Credentials:** When `HANAMEDIA_AUTH_API_URL` is unset or unreachable, the application fails closed. No default credentials exist in source code or builds.
- **Continuous Revocation Guard:** Periodic server-side session verification halts all running jobs immediately and locks the UI if Super Admin privileges are revoked.

## 2. Network & SSRF Defenses (`app/security/ssrf.py`)
- Enforces `http`/`https` schemes only (blocks `file://`, `ftp://`, `gopher://`, `javascript://`, embedded URL credentials).
- Resolves target hostnames before every initial request and every HTTP redirect hop, blocking:
  - `localhost`, `*.localhost`, `*.local`, `*.internal`, `*.lan`
  - Loopback (`127.0.0.0/8`, `::1`, `::ffff:127.0.0.1`)
  - RFC 1918 private networks (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`)
  - Link-local & Cloud Metadata endpoints (`169.254.169.254`, `169.254.0.0/16`, `metadata.google.internal`, `100.100.100.200`, `fd00:ec2::254`)
  - CGNAT (`100.64.0.0/10`), multicast, reserved, and unspecified ranges
- TLS certificate verification uses `certifi` and is never disabled.

## 3. Credential Storage & Redaction
- Access/refresh tokens, proxy passwords, and external API keys are stored via `keyring` (Windows Credential Locker on Windows). They are **never** written in plaintext to SQLite, settings tables, or Git.
- `app/core/logging_setup.py` automatically redacts proxy credentials (`scheme://user:pass@host`, `ip:port:user:pass`), Bearer tokens, and secret key/value pairs from all logs, error tables, and audit trails.

## 4. Proxy Compliance
- When required proxy mode (including US proxy enforcement) is enabled and no matching `ONLINE` proxy exists, tasks halt safely (`ProxyRequiredError`) and **never** fall back to the host's real IP.
- Proxies must never be used to bypass CAPTCHAs, IP bans, or unauthorized access controls.

## 5. Data & Export Safety
- All database access uses strictly parameterized SQLAlchemy 2.0 queries (zero string-concatenated SQL).
- CSV and Excel exports neutralize spreadsheet formula-injection payloads (`=`, `+`, `-`, `@`, `\t`, `\r`).
- No spam sending, no SMTP mailbox probing, and no leaked-data harvesting features exist in this codebase.

## 6. Reporting Security Vulnerabilities
Report suspected vulnerabilities directly to HanaMedia Security Engineering internally; do not open public issues containing exploit details or credentials.
