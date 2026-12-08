# API Integration Specification — HanaMedia Auth & Cloudflare Email Routing (`v1.1.0`)

## 1. Real HanaMedia Authentication Modes (Auto-Configured)

### Mode 1 (Default): `hanamedia_license` — Real `Payne2003/hanamedia` Ed25519 + Live Revocation
Sourced directly from `Payne2003/hanamedia/runner/license_trust.py` and `runner/license.py`:
- **Pinned Root Public Key:** `y0UGCTQNhS5ZBtpDaHAq0O_VOGwZF9eON4k7ba8m40s` (`kid = 7e4f8d231675`)
- **Live HTTPS Revocation Endpoint (auto-configured default):**
  `https://raw.githubusercontent.com/Payne2003/hanamedia/license-revocations/revoked.txt`
- **Accepted Super Admin Credentials:**
  1. Root-signed `HANA1.<payload>.<sig>` license key with `role == "super_admin"`, valid ISO `expires >= today`, and ID not present in the live signed `HANAREV1` revocation list.
  2. Root Ed25519 `signing.key` matching `kid = 7e4f8d231675`, verified online against the live signed `HANAREV1` document.
- **Fail-Closed Guarantee:** If the revocation endpoint is unreachable, signature fails, key is expired/revoked, or role is not `super_admin`, access is denied and active jobs halt immediately.

### Mode 2: `hanapower_supabase` — Real `Payne2003/hanapower` Backend
- **Default LAN/Cloud URL:** `https://hanapower.lan` (Caddy on-prem gateway) or `https://<project-ref>.supabase.co` (Supabase Cloud)
- **Supabase Anon Key:** Entered directly in the Login Dialog (saved securely in Windows Credential Vault) or via `HANAMEDIA_SUPABASE_ANON_KEY`.
- **Real Endpoints:**
  - `POST /auth/v1/token?grant_type=password` (login)
  - `POST /auth/v1/token?grant_type=refresh_token` (token refresh)
  - `POST /auth/v1/logout` (session revocation)
  - `POST /rest/v1/rpc/get_my_context` (server-side RBAC verifying `is_active == true` and `system_admin` / `super_admin` in `roles`)

### Mode 3: `hanamedia_api` — Dedicated HanaMedia Auth REST API
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me` *(requires `role == "SUPER_ADMIN"`, `is_active == true`)*
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/authorize` *(checks sensitive actions including `cloudflare:manage`, `export:execute`, `job:manage`, etc.)*
- `POST /api/v1/auth/logout`

---

## 2. Cloudflare Email Routing API (`xaykenhyoutube.vn`)

- **Base URL:** `https://api.cloudflare.com/client/v4` (strict HTTPS + `certifi` TLS verification)
- **Authentication:** Scoped Least-Privilege Bearer API Token (`Authorization: Bearer <token>`) stored exclusively in OS Credential Vault (`keyring`). Global API Keys are never requested or stored.

### Minimum Required Cloudflare API Token Permissions
Create a custom token in **Cloudflare Dashboard → My Profile → API Tokens → Create Custom Token** scoped strictly to the **`xaykenhyoutube.vn`** zone and its account:
1. **Zone → Zone → Read** *(resolve `zone_id` and zone status)*
2. **Zone → DNS → Read** *(inspect required Email Routing MX/SPF/TXT records)*
3. **Zone → Email Routing Rules → Edit** *(list, create, enable/disable, delete forwarding rules)*
4. **Account → Email Routing Addresses → Edit** *(list, add, delete destination addresses)*
5. **Zone → Analytics → Read** *(read Email Routing activity logs via GraphQL `emailRoutingAdaptive`)*

### Endpoints Used
- `GET /user/tokens/verify`
- `GET /zones?name=xaykenhyoutube.vn`
- `GET /zones/{zone_id}/email/routing`
- `GET /zones/{zone_id}/email/routing/dns`
- `GET / POST / DELETE /accounts/{account_id}/email/routing/addresses`
- `GET / POST / PUT / DELETE /zones/{zone_id}/email/routing/rules`
- `POST /graphql` (`emailRoutingAdaptive`)

> **Compliance Policy:** This integration manages Cloudflare Email Routing administration only. It does **not** automate Google or YouTube account creation.
