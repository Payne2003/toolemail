"""AuditRepository for append-only redacted operational and security audit logs."""

from __future__ import annotations

from sqlalchemy import desc, func, or_, select

from app.core.logging_setup import redact_secrets
from app.database.base import DatabaseManager
from app.models.audit_log import AuditLogRecord


class AuditRepository:
    """Append-only audit trail repository."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def append(
        self,
        *,
        action: str,
        actor_id: str = "system",
        actor_email: str = "",
        actor_role: str = "",
        resource: str = "",
        status: str = "SUCCESS",
        details: str = "",
    ) -> AuditLogRecord:
        with self._db.session() as session:
            rec = AuditLogRecord(
                actor_id=actor_id[:120],
                actor_email=actor_email[:200],
                actor_role=actor_role[:40],
                action=action[:80],
                resource=redact_secrets(resource)[:255],
                status=status[:32],
                details=redact_secrets(details)[:4000],
            )
            session.add(rec)
            session.flush()
            return rec

    def list_logs(self, *, search: str = "", action: str = "", limit: int = 300) -> list[AuditLogRecord]:
        with self._db.session() as session:
            stmt = select(AuditLogRecord).order_by(desc(AuditLogRecord.id)).limit(limit)
            if action.strip():
                stmt = stmt.where(AuditLogRecord.action == action.strip())
            if search.strip():
                term = f"%{search.strip().lower()}%"
                stmt = stmt.where(
                    or_(
                        func.lower(AuditLogRecord.action).like(term),
                        func.lower(AuditLogRecord.actor_email).like(term),
                        func.lower(AuditLogRecord.resource).like(term),
                        func.lower(AuditLogRecord.details).like(term),
                    )
                )
            return list(session.scalars(stmt).all())
