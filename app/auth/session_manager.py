"""Session lifecycle manager enforcing continuous server-side Super Admin authorization."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.auth.client import HanaMediaAuthClient
from app.auth.models import AuthorizationDecision, AuthSession, SensitiveAction, UserProfile
from app.core.events import EventBus
from app.core.exceptions import AuthorizationError, SessionRevokedError
from app.security.credential_store import CredentialStore

logger = logging.getLogger("hanamedia.auth.session")

_KEY_ACCESS = "auth.access_token"
_KEY_REFRESH = "auth.refresh_token"
_KEY_SUPABASE_ANON = "auth.supabase_anon_key"


class AuthSessionManager:
    """Manages active Super Admin session, token storage in OS keyring, refresh, and instant revocation."""

    def __init__(
        self,
        client: HanaMediaAuthClient,
        credential_store: CredentialStore,
        event_bus: EventBus | None = None,
    ) -> None:
        self._client = client
        self._credentials = credential_store
        self._event_bus = event_bus
        self._lock = threading.RLock()
        self._session: AuthSession | None = None
        self._revocation_hooks: list[Callable[[str], None]] = []

        # Restore saved Supabase Anon Key from OS keyring if not already set via env
        if not self._client.supabase_anon_key:
            stored_anon = self._credentials.get_secret(_KEY_SUPABASE_ANON)
            if stored_anon:
                self._client.supabase_anon_key = stored_anon

    @property
    def client(self) -> HanaMediaAuthClient:
        return self._client

    def reconfigure_client(
        self,
        base_url: str,
        *,
        provider: str | None = None,
        supabase_anon_key: str | None = None,
    ) -> None:
        with self._lock:
            self._client.base_url = str(base_url or "").strip().rstrip("/")
            if provider:
                self._client.provider = provider
            if supabase_anon_key is not None:
                cleaned = supabase_anon_key.strip()
                self._client.supabase_anon_key = cleaned
                if cleaned:
                    self._credentials.set_secret(_KEY_SUPABASE_ANON, cleaned)
                else:
                    self._credentials.delete_secret(_KEY_SUPABASE_ANON)

    def register_revocation_hook(self, hook: Callable[[str], None]) -> None:
        """Register callback executed immediately when Super Admin session is revoked (e.g. halt jobs)."""
        with self._lock:
            if hook not in self._revocation_hooks:
                self._revocation_hooks.append(hook)

    @property
    def current_session(self) -> AuthSession | None:
        with self._lock:
            return self._session

    @property
    def current_user(self) -> UserProfile | None:
        with self._lock:
            return self._session.user if self._session else None

    @property
    def is_authenticated(self) -> bool:
        with self._lock:
            return (
                self._session is not None
                and not self._session.is_expired
                and self._session.user.is_super_admin(provider=self._session.provider)
            )

    async def login(self, identifier: str, password: str) -> AuthSession:
        session = await self._client.login(identifier, password)
        with self._lock:
            self._session = session
            self._credentials.set_secret(_KEY_ACCESS, session.access_token)
            if session.refresh_token:
                self._credentials.set_secret(_KEY_REFRESH, session.refresh_token)
        logger.info("Super Admin login verified for %s", session.user.email)
        if self._event_bus:
            self._event_bus.publish("auth.login", {"user_id": session.user.user_id, "email": session.user.email})
        return session

    async def verify_or_refresh(self) -> UserProfile:
        """Verify session against backend; refresh if expiring soon; revoke immediately on failure."""
        with self._lock:
            session = self._session
        if session is None:
            raise SessionRevokedError("No active Super Admin session.")

        try:
            # Proactively refresh if token expires within 60 seconds
            if datetime.now(UTC) + timedelta(seconds=60) >= session.expires_at:
                refreshed = await self._client.refresh_session(session)
                with self._lock:
                    self._session = refreshed
                    self._credentials.set_secret(_KEY_ACCESS, refreshed.access_token)
                    if refreshed.refresh_token:
                        self._credentials.set_secret(_KEY_REFRESH, refreshed.refresh_token)
                return refreshed.user

            profile = await self._client.verify_session(session)
            with self._lock:
                if self._session is not None:
                    self._session.user = profile
                    self._session.verified_at = datetime.now(UTC)
            return profile
        except (SessionRevokedError, AuthorizationError) as exc:
            self._trigger_revocation(str(exc))
            raise SessionRevokedError(str(exc)) from exc

    async def require_server_authorization(
        self,
        action: SensitiveAction,
        resource: dict | None = None,
    ) -> AuthorizationDecision:
        """Enforce server-side authorization before every sensitive operation."""
        await self.verify_or_refresh()
        with self._lock:
            session = self._session
        if session is None:
            raise SessionRevokedError("Super Admin session is no longer active.")
        try:
            return await self._client.authorize_action(session, action, resource=resource)
        except SessionRevokedError as exc:
            self._trigger_revocation(str(exc))
            raise

    async def logout(self) -> None:
        with self._lock:
            session = self._session
            self._session = None
            self._credentials.delete_secret(_KEY_ACCESS)
            self._credentials.delete_secret(_KEY_REFRESH)
        if session is not None:
            await self._client.logout(session)
            logger.info("Super Admin logged out: %s", session.user.email)
            if self._event_bus:
                self._event_bus.publish("auth.logout", {"user_id": session.user.user_id, "email": session.user.email})

    def _trigger_revocation(self, reason: str) -> None:
        logger.warning("Session revoked: %s", reason)
        with self._lock:
            self._session = None
            self._credentials.delete_secret(_KEY_ACCESS)
            self._credentials.delete_secret(_KEY_REFRESH)
            hooks = list(self._revocation_hooks)
        for hook in hooks:
            try:
                hook(reason)
            except Exception as exc:  # noqa: BLE001
                logger.error("Revocation hook failed: %s", exc)
        if self._event_bus:
            self._event_bus.publish("auth.revoked", {"reason": reason})
