"""CloudflareEmailRecord ORM model storing bulk-generated forwarding/catch-all emails."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class BulkGenerationMode(StrEnum):
    """Supported modes for Cloudflare bulk email generation."""

    CATCH_ALL = "CATCH_ALL"
    CLOUDFLARE_API = "CLOUDFLARE_API"


class NamingStyle(StrEnum):
    """Naming patterns for bulk email generation."""

    SEQUENTIAL = "SEQUENTIAL"
    RANDOM = "RANDOM"


class CloudflareEmailRecord(Base):
    """Persisted bulk-generated email address for Cloudflare Email Routing domains (e.g. xaykenhyoutube.vn)."""

    __tablename__ = "cloudflare_generated_emails"
    __table_args__ = (
        UniqueConstraint("email", name="uq_cloudflare_generated_emails_email"),
        Index("ix_cf_gen_domain_mode", "domain", "mode"),
        Index("ix_cf_gen_created", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    prefix: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    naming_style: Mapped[str] = mapped_column(String(24), nullable=False, default=NamingStyle.SEQUENTIAL.value)
    mode: Mapped[str] = mapped_column(String(24), nullable=False, default=BulkGenerationMode.CATCH_ALL.value)
    destination_email: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    cloudflare_rule_id: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_by: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
