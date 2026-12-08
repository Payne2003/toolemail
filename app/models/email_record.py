"""EmailRecord ORM model with indexes and unique constraint on normalized email."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class VerificationStatus(StrEnum):
    """Canonical verification statuses distinguishing technical DNS/MX vs provider checks."""

    SYNTAX_VALID = "SYNTAX VALID"
    DOMAIN_VALID = "DOMAIN VALID"
    MX_AVAILABLE = "MX AVAILABLE"
    INVALID = "INVALID"
    DUPLICATE = "DUPLICATE"
    UNVERIFIED = "UNVERIFIED"
    VERIFIED_BY_PROVIDER = "VERIFIED BY PROVIDER"


class EmailRecord(Base):
    """Persisted B2B contact email record."""

    __tablename__ = "email_records"
    __table_args__ = (
        UniqueConstraint("email", name="uq_email_records_email"),
        Index("ix_email_records_domain_country", "domain", "country"),
        Index("ix_email_records_status_date", "verification_status", "collection_date"),
        Index("ix_email_records_industry", "industry"),
        Index("ix_email_records_job_id", "job_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    website: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    country: Mapped[str] = mapped_column(String(120), nullable=False, default="", index=True)
    state: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    industry: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False, default="")
    verification_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default=VerificationStatus.UNVERIFIED.value,
        index=True,
    )
    is_business_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_disposable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    collection_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        index=True,
    )
    last_verification_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    job_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
    )
