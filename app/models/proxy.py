"""ProxyRecord ORM model — stores only credential_key reference, NEVER plaintext passwords."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ProxyScheme(StrEnum):
    HTTP = "http"
    HTTPS = "https"
    SOCKS5 = "socks5"


class ProxyStatus(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    TIMEOUT = "TIMEOUT"
    AUTH_FAILED = "AUTH FAILED"
    UNKNOWN_LOCATION = "UNKNOWN LOCATION"
    UNCHECKED = "UNCHECKED"


class ProxyRecord(Base):
    """Persisted proxy endpoint metadata (password stored separately in OS CredentialStore)."""

    __tablename__ = "proxies"
    __table_args__ = (
        UniqueConstraint("scheme", "host", "port", "username", name="uq_proxies_endpoint"),
        Index("ix_proxies_country_status", "country_code", "status", "enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    scheme: Mapped[str] = mapped_column(String(16), nullable=False, default=ProxyScheme.HTTP.value)
    host: Mapped[str] = mapped_column(String(255), nullable=False)
    port: Mapped[int] = mapped_column(Integer, nullable=False)
    username: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    credential_key: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    is_static: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default=ProxyStatus.UNCHECKED.value)
    external_ip: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    country_code: Mapped[str] = mapped_column(String(8), nullable=False, default="", index=True)
    country_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_error: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
