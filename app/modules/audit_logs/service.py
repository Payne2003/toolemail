"""AuditService recording structured Super Admin & system events with automatic redaction."""

from __future__ import annotations

from app.auth.session_manager import AuthSessionManager
from app.models.audit_log import AuditLogRecord
from app.repositories.audit_repo import AuditRepository


class AuditService:
    """High-level audit logging facade attaching active actor identity automatically."""

    def __init__(self, repo: AuditRepository, auth_manager: AuthSessionManager) -> None:
        self._repo = repo
        self._auth = auth_manager

    def log(
        self,
        action: str,
        *,
        resource: str = "",
        status: str = "SUCCESS",
        details: str = "",
    ) -> AuditLogRecord:
        user = self._auth.current_user
        return self._repo.append(
            action=action,
            actor_id=user.user_id if user else "system",
            actor_email=user.email if user else "",
            actor_role=user.role if user else "",
            resource=resource,
            status=status,
            details=details,
        )

    def list_logs(self, *, search: str = "", action: str = "", limit: int = 300) -> list[AuditLogRecord]:
        return self._repo.list_logs(search=search, action=action, limit=limit)
