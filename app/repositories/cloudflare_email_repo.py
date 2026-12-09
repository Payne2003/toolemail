"""CloudflareEmailRepository persisting bulk-generated Cloudflare emails with automatic deduplication."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, desc, func, or_, select
from sqlalchemy.exc import IntegrityError

from app.database.base import DatabaseManager
from app.models.cloudflare_email import CloudflareEmailRecord


class CloudflareEmailRepository:
    """Parameterized SQLAlchemy repository for bulk-generated Cloudflare emails."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def existing_emails_for_domain(self, domain: str) -> set[str]:
        clean = domain.strip().lower()
        with self._db.session() as session:
            rows = session.scalars(
                select(CloudflareEmailRecord.email).where(CloudflareEmailRecord.domain == clean)
            ).all()
            return {str(r).strip().lower() for r in rows}

    def insert_record(
        self,
        *,
        email: str,
        domain: str,
        prefix: str,
        naming_style: str,
        mode: str,
        destination_email: str,
        cloudflare_rule_id: str = "",
        status: str = "ACTIVE",
        created_by: str = "",
    ) -> tuple[CloudflareEmailRecord | None, bool]:
        """Insert one normalized generated email; returns (record, created) without duplicating."""
        norm = email.strip().lower()
        with self._db.session() as session:
            existing = session.scalar(
                select(CloudflareEmailRecord).where(CloudflareEmailRecord.email == norm)
            )
            if existing is not None:
                return existing, False

            rec = CloudflareEmailRecord(
                email=norm,
                domain=domain.strip().lower(),
                prefix=prefix.strip().lower()[:80],
                naming_style=naming_style[:24],
                mode=mode[:24],
                destination_email=destination_email.strip().lower()[:320],
                cloudflare_rule_id=cloudflare_rule_id[:120],
                status=status[:32],
                created_by=created_by[:160],
                created_at=datetime.now(UTC),
            )
            session.add(rec)
            try:
                session.flush()
                return rec, True
            except IntegrityError:
                session.rollback()
                return None, False

    def list_records(
        self,
        *,
        domain: str = "",
        mode: str = "",
        search: str = "",
        limit: int = 5000,
    ) -> list[CloudflareEmailRecord]:
        with self._db.session() as session:
            stmt = (
                select(CloudflareEmailRecord)
                .order_by(desc(CloudflareEmailRecord.id))
                .limit(max(1, min(limit, 10000)))
            )
            if domain.strip():
                stmt = stmt.where(CloudflareEmailRecord.domain == domain.strip().lower())
            if mode.strip():
                stmt = stmt.where(CloudflareEmailRecord.mode == mode.strip().upper())
            if search.strip():
                term = f"%{search.strip().lower()}%"
                stmt = stmt.where(
                    or_(
                        func.lower(CloudflareEmailRecord.email).like(term),
                        func.lower(CloudflareEmailRecord.destination_email).like(term),
                        func.lower(CloudflareEmailRecord.prefix).like(term),
                        func.lower(CloudflareEmailRecord.cloudflare_rule_id).like(term),
                    )
                )
            return list(session.scalars(stmt).all())

    def delete_by_ids(self, ids: list[int]) -> int:
        if not ids:
            return 0
        with self._db.session() as session:
            res = session.execute(delete(CloudflareEmailRecord).where(CloudflareEmailRecord.id.in_(ids)))
            return int(res.rowcount or 0)
