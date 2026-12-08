"""Official HanaMedia Authentication & Server-Side RBAC API client.

Security guarantees:
- Enforces HTTPS with TLS certificate verification (certifi) in production.
- Never hardcodes accounts, passwords, or bypass keys.
- Never trusts client-supplied roles; always resolves identity & RBAC from backend server.
- Supports official HanaMedia Auth REST API and optional HanaPower Supabase adapter.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

import httpx

from app.auth.models import AuthorizationDecision, AuthSession, SensitiveAction, UserProfile
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    SessionRevokedError,
)
from app.core.logging_setup import redact_secrets
from app.security.ssrf import tls_ssl_context

logger = logging.getLogger("hanamedia.auth.client")


class HanaMediaAuthClient:
    """Async HTTP client for HanaMedia Super Admin authentication and authorization."""

    def __init__(
        self,
        base_url: str,
        *,
        provider: str = "hanamedia_api",
        supabase_anon_key: str = "",
        timeout: float = 15.0,
        allow_insecure_test_url: bool = False,
    ) -> None:
        self.base_url = str(base_url or "").strip().rstrip("/")
        self.provider = provider
        self.supabase_anon_key = supabase_anon_key.strip()
        self.timeout = timeout
        self.allow_insecure_test_url = allow_insecure_test_url

    def _validate_base_url(self) -> str:
        if not self.base_url:
            raise ConfigurationError(
                "HANAMEDIA_AUTH_API_URL is not configured. Official HanaMedia Auth API (HTTPS) is required; "
                "offline authentication bypass is strictly disabled."
            )
        parsed = urlparse(self.base_url)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        if scheme == "https":
            return self.base_url
        if scheme == "http" and self.allow_insecure_test_url and host in ("127.0.0.1", "localhost"):
            return self.base_url
        raise ConfigurationError(
            "HanaMedia Auth API URL must use HTTPS with valid TLS certificates."
        )

    def _make_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._validate_base_url(),
            verify=tls_ssl_context(),
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=False,
        )

    def _base_headers(self, access_token: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "HanaMediaEmailFinderPro/1.0",
        }
        if self.provider == "hanapower_supabase" and self.supabase_anon_key:
            headers["apikey"] = self.supabase_anon_key
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    def _assert_super_admin(self, profile: UserProfile) -> None:
        if not profile.is_active or profile.account_status.strip().upper() not in ("ACTIVE", "ENABLED", "OK"):
            raise AuthorizationError(
                f"Account '{profile.email}' is inactive or suspended (status={profile.account_status})."
            )
        if not profile.is_super_admin(provider=self.provider):
            roles_str = ", ".join(sorted(profile.normalized_roles())) or "NONE"
            raise AuthorizationError(
                f"Access denied: SUPER_ADMIN role required from HanaMedia backend (detected roles: {roles_str})."
            )

    async def login(self, identifier: str, password: str) -> AuthSession:
        """Authenticate against official HanaMedia backend and verify SUPER_ADMIN role."""
        self._validate_base_url()
        ident = identifier.strip()
        if not ident or not password:
            raise AuthenticationError("Email/username and password are required.")

        try:
            async with self._make_client() as client:
                if self.provider == "hanapower_supabase":
                    return await self._login_hanapower(client, ident, password)
                return await self._login_hanamedia_api(client, ident, password)
        except (AuthenticationError, AuthorizationError, ConfigurationError):
            raise
        except httpx.HTTPError as exc:
            logger.error("Auth API connection error: %s", redact_secrets(str(exc)))
            raise AuthenticationError(
                f"Unable to reach HanaMedia Authentication API: {type(exc).__name__}"
            ) from exc

    async def _login_hanamedia_api(
        self, client: httpx.AsyncClient, identifier: str, password: str
    ) -> AuthSession:
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": identifier, "username": identifier, "password": password},
            headers=self._base_headers(),
        )
        if resp.status_code in (401, 400):
            detail = _extract_error(resp, "Invalid credentials.")
            raise AuthenticationError(detail)
        if resp.status_code == 403:
            detail = _extract_error(resp, "Account forbidden or lacks SUPER_ADMIN privilege.")
            raise AuthorizationError(detail)
        if resp.status_code >= 500:
            raise AuthenticationError(f"Authentication server error ({resp.status_code}).")
        resp.raise_for_status()

        data = resp.json()
        access_token = str(data.get("access_token") or "").strip()
        refresh_token = str(data.get("refresh_token") or "").strip()
        expires_in = int(data.get("expires_in") or 900)
        if not access_token:
            raise AuthenticationError("Authentication API returned no access token.")

        # Always fetch authoritative identity & role from /api/v1/auth/me (never trust login body alone)
        profile = await self._fetch_me_hanamedia(client, access_token)
        self._assert_super_admin(profile)

        return AuthSession(
            user=profile,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=max(60, expires_in)),
            provider=self.provider,
        )

    async def _fetch_me_hanamedia(self, client: httpx.AsyncClient, access_token: str) -> UserProfile:
        resp = await client.get("/api/v1/auth/me", headers=self._base_headers(access_token))
        if resp.status_code == 401:
            raise SessionRevokedError("Session expired or revoked by HanaMedia backend.")
        if resp.status_code == 403:
            raise AuthorizationError(_extract_error(resp, "SUPER_ADMIN access denied by backend."))
        resp.raise_for_status()
        payload = resp.json()
        user_obj = payload.get("user") if isinstance(payload.get("user"), dict) else payload
        return UserProfile(
            user_id=str(user_obj.get("user_id") or user_obj.get("id") or ""),
            email=str(user_obj.get("email") or ""),
            full_name=str(user_obj.get("full_name") or user_obj.get("name") or ""),
            role=str(user_obj.get("role") or ""),
            roles=[str(r) for r in (user_obj.get("roles") or [])],
            is_active=bool(user_obj.get("is_active", True)),
            account_status=str(user_obj.get("status") or user_obj.get("account_status") or "ACTIVE"),
            session_id=str(user_obj.get("session_id") or payload.get("session_id") or ""),
            org_name=str(user_obj.get("org_name") or "HanaMedia"),
        )

    async def _login_hanapower(
        self, client: httpx.AsyncClient, email: str, password: str
    ) -> AuthSession:
        if not self.supabase_anon_key:
            raise ConfigurationError("HANAMEDIA_SUPABASE_ANON_KEY is required for hanapower_supabase mode.")
        resp = await client.post(
            "/auth/v1/token",
            params={"grant_type": "password"},
            json={"email": email, "password": password},
            headers=self._base_headers(),
        )
        if resp.status_code in (400, 401):
            raise AuthenticationError(_extract_error(resp, "Invalid HanaPower credentials."))
        resp.raise_for_status()
        data = resp.json()
        access_token = str(data.get("access_token") or "").strip()
        refresh_token = str(data.get("refresh_token") or "").strip()
        expires_in = int(data.get("expires_in") or 3600)
        if not access_token:
            raise AuthenticationError("HanaPower auth did not return an access token.")

        profile = await self._fetch_me_hanapower(client, access_token)
        self._assert_super_admin(profile)

        return AuthSession(
            user=profile,
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=max(60, expires_in)),
            provider=self.provider,
        )

    async def _fetch_me_hanapower(self, client: httpx.AsyncClient, access_token: str) -> UserProfile:
        resp = await client.post(
            "/rest/v1/rpc/get_my_context",
            json={},
            headers=self._base_headers(access_token),
        )
        if resp.status_code == 401:
            raise SessionRevokedError("HanaPower session expired or revoked.")
        resp.raise_for_status()
        ctx = resp.json()
        if not isinstance(ctx, dict) or not ctx.get("user_id"):
            raise SessionRevokedError("HanaPower user context unavailable.")
        roles = [str(r) for r in (ctx.get("roles") or [])]
        primary_role = roles[0] if roles else ""
        return UserProfile(
            user_id=str(ctx["user_id"]),
            email=str(ctx.get("email") or ""),
            full_name=str(ctx.get("full_name") or ""),
            role=primary_role,
            roles=roles,
            is_active=bool(ctx.get("is_active", False)),
            account_status="ACTIVE" if ctx.get("is_active") else "DISABLED",
            org_name=str(ctx.get("org_name") or "HanaMedia"),
        )

    async def verify_session(self, session: AuthSession) -> UserProfile:
        """Re-validate active session & SUPER_ADMIN status directly with the backend server."""
        self._validate_base_url()
        try:
            async with self._make_client() as client:
                if self.provider == "hanapower_supabase":
                    profile = await self._fetch_me_hanapower(client, session.access_token)
                else:
                    profile = await self._fetch_me_hanamedia(client, session.access_token)
                self._assert_super_admin(profile)
                return profile
        except AuthorizationError as exc:
            raise SessionRevokedError(str(exc)) from exc
        except httpx.HTTPError as exc:
            raise SessionRevokedError(f"Session verification failed: {type(exc).__name__}") from exc

    async def refresh_session(self, session: AuthSession) -> AuthSession:
        """Refresh access token via backend and re-verify SUPER_ADMIN role."""
        self._validate_base_url()
        if not session.refresh_token:
            raise SessionRevokedError("No refresh token available; please log in again.")

        try:
            async with self._make_client() as client:
                if self.provider == "hanapower_supabase":
                    resp = await client.post(
                        "/auth/v1/token",
                        params={"grant_type": "refresh_token"},
                        json={"refresh_token": session.refresh_token},
                        headers=self._base_headers(),
                    )
                else:
                    resp = await client.post(
                        "/api/v1/auth/refresh",
                        json={"refresh_token": session.refresh_token},
                        headers=self._base_headers(session.access_token),
                    )

                if resp.status_code in (400, 401, 403):
                    raise SessionRevokedError(_extract_error(resp, "Refresh token rejected or revoked."))
                resp.raise_for_status()
                data = resp.json()
                new_access = str(data.get("access_token") or "").strip()
                new_refresh = str(data.get("refresh_token") or session.refresh_token).strip()
                expires_in = int(data.get("expires_in") or 900)
                if not new_access:
                    raise SessionRevokedError("Refresh endpoint returned no access token.")

                if self.provider == "hanapower_supabase":
                    profile = await self._fetch_me_hanapower(client, new_access)
                else:
                    profile = await self._fetch_me_hanamedia(client, new_access)
                self._assert_super_admin(profile)

                return AuthSession(
                    user=profile,
                    access_token=new_access,
                    refresh_token=new_refresh,
                    expires_at=datetime.now(UTC) + timedelta(seconds=max(60, expires_in)),
                    provider=self.provider,
                )
        except (SessionRevokedError, AuthorizationError):
            raise
        except httpx.HTTPError as exc:
            raise SessionRevokedError(f"Token refresh network error: {type(exc).__name__}") from exc

    async def authorize_action(
        self,
        session: AuthSession,
        action: SensitiveAction,
        resource: dict | None = None,
    ) -> AuthorizationDecision:
        """Request server-side authorization decision for a sensitive operation."""
        self._validate_base_url()
        try:
            async with self._make_client() as client:
                if self.provider == "hanapower_supabase":
                    profile = await self._fetch_me_hanapower(client, session.access_token)
                    self._assert_super_admin(profile)
                    return AuthorizationDecision(
                        allowed=True,
                        action=action.value,
                        reason="Verified active system_admin/super_admin via get_my_context",
                    )

                resp = await client.post(
                    "/api/v1/auth/authorize",
                    json={"action": action.value, "resource": resource or {}},
                    headers=self._base_headers(session.access_token),
                )
                if resp.status_code == 401:
                    raise SessionRevokedError("Session expired or revoked during authorization check.")
                if resp.status_code == 403:
                    raise AuthorizationError(
                        _extract_error(resp, f"Server denied sensitive action '{action.value}'.")
                    )
                resp.raise_for_status()
                body = resp.json()
                allowed = bool(body.get("allowed", False))
                decision = AuthorizationDecision(
                    allowed=allowed,
                    action=action.value,
                    reason=str(body.get("reason") or ""),
                    policy_version=str(body.get("policy_version") or ""),
                )
                if not decision.allowed:
                    raise AuthorizationError(
                        decision.reason or f"Backend authorization denied for '{action.value}'."
                    )
                return decision
        except (SessionRevokedError, AuthorizationError):
            raise
        except httpx.HTTPError as exc:
            raise AuthorizationError(
                f"Cannot verify server-side authorization for '{action.value}': {type(exc).__name__}"
            ) from exc

    async def logout(self, session: AuthSession) -> None:
        """Revoke active session on the HanaMedia backend server."""
        if not self.base_url:
            return
        try:
            async with self._make_client() as client:
                if self.provider == "hanapower_supabase":
                    await client.post("/auth/v1/logout", headers=self._base_headers(session.access_token))
                else:
                    await client.post(
                        "/api/v1/auth/logout",
                        json={"refresh_token": session.refresh_token},
                        headers=self._base_headers(session.access_token),
                    )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Remote logout returned error (local session still wiped): %s", type(exc).__name__)


def _extract_error(resp: httpx.Response, fallback: str) -> str:
    try:
        data = resp.json()
        for key in ("detail", "message", "error_description", "error"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                return redact_secrets(val.strip())
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not parse error JSON payload: %s", type(exc).__name__)
    return fallback
