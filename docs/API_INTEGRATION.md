# API Integration Specification — HanaMedia Auth & Licensed Providers

## 1. Existing HanaMedia Ecosystem Audit

Before implementing authentication, existing repositories under `Payne2003` were inspected:

1. **`Payne2003/hanamedia`**:
   - Desktop PySide6 app + local loopback HTTP server (`127.0.0.1:8765`).
   - Uses offline Ed25519 signed license keys (`HANA1.*`) + GitHub revocation list (`Payne2003/hanamedia` branch `license-revocations`) where Super Admin is identified by holding a local `signing.key`.
   - `proxy_store_server` provides HMAC session tokens for customers (`/v1/auth/license`) and sellers (`/v1/auth/seller`), not a centralized Super Admin RBAC REST API.
2. **`Payne2003/hanapower`**:
   - Next.js + Supabase internal ERP/CRM web application.
   - Uses Supabase GoTrue Auth (`/auth/v1/token`, `/auth/v1/logout`) + PostgREST RPC `POST /rest/v1/rpc/get_my_context` returning `{user_id, email, full_name, is_active, roles, permissions}` with `system_admin` as the top administrative role.
   - No public production URL is committed in the repository.

### Current Production Blocker Note
Neither existing repository currently publishes a live HTTPS production Auth & Authorization endpoint for **HanaMedia Email Finder Pro**. In strict compliance with security requirements:
- **Zero fake/offline login bypasses or hardcoded credentials exist in production code.**
- The desktop application ships with full production clients for **both** the official HanaMedia Auth REST API contract below and the HanaPower Supabase adapter, failing closed until `HANAMEDIA_AUTH_API_URL` is configured to a valid HTTPS server.

---

## 2. Official HanaMedia Auth REST API Contract (`HANAMEDIA_AUTH_PROVIDER=hanamedia_api`)

All endpoints must be served over **HTTPS** with valid TLS certificates.

### `POST /api/v1/auth/login`
Request:
```json
{ "email": "superadmin@hanamedia.vn", "username": "superadmin@hanamedia.vn", "password": "<secret>" }
```
Response (`200 OK`):
```json
{ "access_token": "<jwt>", "refresh_token": "<refresh>", "expires_in": 900 }
```

### `GET /api/v1/auth/me`
Header: `Authorization: Bearer <access_token>`
Response (`200 OK`):
```json
{
  "user": {
    "user_id": "usr_001",
    "email": "superadmin@hanamedia.vn",
    "full_name": "HanaMedia Super Admin",
    "role": "SUPER_ADMIN",
    "roles": ["SUPER_ADMIN"],
    "is_active": true,
    "status": "ACTIVE",
    "session_id": "sess_abc"
  }
}
```
> Only `role == "SUPER_ADMIN"` (with `is_active == true` and `status == "ACTIVE"`) is permitted.

### `POST /api/v1/auth/refresh`
Request: `{ "refresh_token": "<refresh>" }` -> Response: `{ "access_token": "<new_jwt>", "refresh_token": "<refresh>", "expires_in": 900 }`

### `POST /api/v1/auth/authorize`
Header: `Authorization: Bearer <access_token>`
Request:
```json
{ "action": "export:execute", "resource": { "format": "xlsx" } }
```
Supported sensitive actions checked server-side:
`domain_finder:run`, `country_finder:run`, `proxy:manage`, `proxy:check`, `email:verify`, `email:delete`, `job:manage`, `export:execute`, `settings:update`, `audit:view`.

Response (`200 OK`):
```json
{ "allowed": true, "reason": "ok", "policy_version": "1.0" }
```

### `POST /api/v1/auth/logout`
Header: `Authorization: Bearer <access_token>` — revokes the active session on the backend.

---

## 3. HanaPower Supabase Adapter (`HANAMEDIA_AUTH_PROVIDER=hanapower_supabase`)
Configure:
- `HANAMEDIA_AUTH_API_URL=https://<your-hanapower-supabase-host>`
- `HANAMEDIA_SUPABASE_ANON_KEY=<anon-key>`

Endpoints used:
- `POST /auth/v1/token?grant_type=password`
- `POST /auth/v1/token?grant_type=refresh_token`
- `POST /auth/v1/logout`
- `POST /rest/v1/rpc/get_my_context` (requires `is_active == true` and `system_admin` or `super_admin` in `roles`).

---

## 4. Optional Licensed External Integrations
- **Licensed Business Directory API (`HANAMEDIA_DIRECTORY_API_URL`):** `GET` with query parameters (`country`, `state`, `city`, `industry`, `category`, `company`, `limit`) and optional `Authorization: Bearer <key>` (stored in OS keyring). Expected JSON array or `{"results": [...]}` containing `company`, `website`, `address_country`, `address_state`, `address_city`, `industry`, and optional `emails`.
- **Licensed Email Verification API (`HANAMEDIA_EMAIL_VERIFIER_API_URL`):** `POST` JSON `{"email": "..."}` with optional Bearer key; returns `{"status": "deliverable|valid|invalid|disposable", "provider": "..."}`.
