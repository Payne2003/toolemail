"""ProxyRepository managing persisted proxy metadata + OS CredentialStore secrets."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import asc, select, update

from app.database.base import DatabaseManager
from app.models.proxy import ProxyRecord, ProxyStatus
from app.security.credential_store import CredentialStore


class ProxyRepository:
    """Persists proxy endpoints in SQLite while keeping passwords exclusively in CredentialStore."""

    def __init__(self, db: DatabaseManager, credentials: CredentialStore) -> None:
        self._db = db
        self._credentials = credentials

    def add_proxy(
        self,
        *,
        scheme: str,
        host: str,
        port: int,
        username: str = "",
        password: str = "",
        label: str = "",
        is_static: bool = True,
        enabled: bool = True,
        is_default: bool = False,
        country_code: str = "",
    ) -> ProxyRecord:
        clean_scheme = scheme.strip().lower()
        clean_host = host.strip()
        clean_user = username.strip()
        cred_key = f"proxy.{uuid.uuid4().hex}" if password else ""

        with self._db.session() as session:
            existing = session.scalar(
                select(ProxyRecord).where(
                    ProxyRecord.scheme == clean_scheme,
                    ProxyRecord.host == clean_host,
                    ProxyRecord.port == int(port),
                    ProxyRecord.username == clean_user,
                )
            )
            if existing is not None:
                if label:
                    existing.label = label[:120]
                if country_code:
                    existing.country_code = country_code.strip().upper()[:8]
                existing.enabled = enabled
                existing.is_static = is_static
                if password:
                    if not existing.credential_key:
                        existing.credential_key = cred_key
                    self._credentials.set_secret(existing.credential_key, password)
                if is_default:
                    session.execute(update(ProxyRecord).values(is_default=False))
                    existing.is_default = True
                session.flush()
                return existing

            if is_default:
                session.execute(update(ProxyRecord).values(is_default=False))

            record = ProxyRecord(
                label=label[:120] or f"{clean_scheme.upper()} {clean_host}:{port}",
                scheme=clean_scheme,
                host=clean_host,
                port=int(port),
                username=clean_user,
                credential_key=cred_key,
                is_static=is_static,
                enabled=enabled,
                is_default=is_default,
                country_code=country_code.strip().upper()[:8],
            )
            session.add(record)
            session.flush()

        if password and cred_key:
            self._credentials.set_secret(cred_key, password)
        return record

    def update_proxy(
        self,
        proxy_id: int,
        *,
        label: str | None = None,
        scheme: str | None = None,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        is_static: bool | None = None,
        enabled: bool | None = None,
        is_default: bool | None = None,
        country_code: str | None = None,
    ) -> ProxyRecord | None:
        with self._db.session() as session:
            rec = session.get(ProxyRecord, proxy_id)
            if rec is None:
                return None
            if label is not None:
                rec.label = label[:120]
            if scheme is not None:
                rec.scheme = scheme.strip().lower()
            if host is not None:
                rec.host = host.strip()
            if port is not None:
                rec.port = int(port)
            if username is not None:
                rec.username = username.strip()
            if is_static is not None:
                rec.is_static = is_static
            if enabled is not None:
                rec.enabled = enabled
            if country_code is not None:
                rec.country_code = country_code.strip().upper()[:8]
            if is_default is True:
                session.execute(update(ProxyRecord).values(is_default=False))
                rec.is_default = True
            elif is_default is False:
                rec.is_default = False

            if password is not None:
                if password:
                    if not rec.credential_key:
                        rec.credential_key = f"proxy.{uuid.uuid4().hex}"
                    self._credentials.set_secret(rec.credential_key, password)
                elif rec.credential_key:
                    self._credentials.delete_secret(rec.credential_key)
                    rec.credential_key = ""
            session.flush()
            return rec

    def update_health(
        self,
        proxy_id: int,
        *,
        status: str,
        external_ip: str = "",
        country_code: str = "",
        country_name: str = "",
        state: str = "",
        city: str = "",
        latency_ms: float | None = None,
        last_error: str = "",
    ) -> ProxyRecord | None:
        with self._db.session() as session:
            rec = session.get(ProxyRecord, proxy_id)
            if rec is None:
                return None
            rec.status = status
            rec.external_ip = external_ip[:64]
            if country_code:
                rec.country_code = country_code.strip().upper()[:8]
            rec.country_name = country_name[:100]
            rec.state = state[:100]
            rec.city = city[:100]
            rec.latency_ms = latency_ms
            rec.last_error = last_error[:300]
            rec.last_checked_at = datetime.now(UTC)
            session.flush()
            return rec

    def delete_proxy(self, proxy_id: int) -> bool:
        with self._db.session() as session:
            rec = session.get(ProxyRecord, proxy_id)
            if rec is None:
                return False
            cred_key = rec.credential_key
            session.delete(rec)
        if cred_key:
            self._credentials.delete_secret(cred_key)
        return True

    def get_by_id(self, proxy_id: int) -> ProxyRecord | None:
        with self._db.session() as session:
            return session.get(ProxyRecord, proxy_id)

    def list_all(self, *, country_code: str = "", only_enabled: bool = False) -> list[ProxyRecord]:
        with self._db.session() as session:
            stmt = select(ProxyRecord).order_by(asc(ProxyRecord.id))
            if country_code.strip():
                stmt = stmt.where(ProxyRecord.country_code == country_code.strip().upper())
            if only_enabled:
                stmt = stmt.where(ProxyRecord.enabled.is_(True))
            return list(session.scalars(stmt).all())

    def get_default_proxy(self) -> ProxyRecord | None:
        with self._db.session() as session:
            return session.scalar(
                select(ProxyRecord).where(ProxyRecord.enabled.is_(True), ProxyRecord.is_default.is_(True))
            )

    def get_best_online_proxy(self, *, country_code: str = "") -> ProxyRecord | None:
        with self._db.session() as session:
            stmt = select(ProxyRecord).where(
                ProxyRecord.enabled.is_(True),
                ProxyRecord.status == ProxyStatus.ONLINE.value,
            )
            if country_code.strip():
                stmt = stmt.where(ProxyRecord.country_code == country_code.strip().upper())
            stmt = stmt.order_by(ProxyRecord.is_default.desc(), asc(ProxyRecord.latency_ms), asc(ProxyRecord.id))
            return session.scalar(stmt)

    def build_proxy_url(self, proxy: ProxyRecord) -> str:
        """Assemble runtime httpx proxy URL by resolving password securely from CredentialStore."""
        password = self._credentials.get_secret(proxy.credential_key) if proxy.credential_key else ""
        if proxy.username:
            from urllib.parse import quote

            u = quote(proxy.username, safe="")
            p = quote(password or "", safe="")
            return f"{proxy.scheme}://{u}:{p}@{proxy.host}:{proxy.port}"
        return f"{proxy.scheme}://{proxy.host}:{proxy.port}"

    def masked_endpoint(self, proxy: ProxyRecord) -> str:
        auth_prefix = f"{proxy.username}:***@" if proxy.username else ""
        return f"{proxy.scheme}://{auth_prefix}{proxy.host}:{proxy.port}"
