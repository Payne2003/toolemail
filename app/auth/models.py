"""Authentication, RBAC, and session data models."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

ALLOWED_HANAMEDIA_ROLES = frozenset({"SUPER_ADMIN"})
ALLOWED_HANAPOWER_ROLES = frozenset({"SUPER_ADMIN", "SYSTEM_ADMIN"})

DISALLOWED_ROLES = frozenset({
    "ADMIN",
    "MANAGER",
    "LEADER",
    "TEAM_LEAD",
    "STAFF",
    "USER",
    "GUEST",
    "VIEWER",
    "CONTENT",
    "EDITOR",
    "ACCOUNTANT",
    "HR",
    "COLLABORATOR",
})


class SensitiveAction(StrEnum):
    """Server-side protected actions requiring active SUPER_ADMIN authorization."""

    DOMAIN_FINDER_RUN = "domain_finder:run"
    COUNTRY_FINDER_RUN = "country_finder:run"
    PROXY_MANAGE = "proxy:manage"
    PROXY_CHECK = "proxy:check"
    EMAIL_VERIFY = "email:verify"
    EMAIL_DELETE = "email:delete"
    JOB_MANAGE = "job:manage"
    EXPORT_EXECUTE = "export:execute"
    SETTINGS_UPDATE = "settings:update"
    AUDIT_VIEW = "audit:view"
    CLOUDFLARE_MANAGE = "cloudflare:manage"


class UserProfile(BaseModel):
    """Server-verified user identity and role profile."""

    user_id: str
    email: str
    full_name: str = ""
    role: str
    roles: list[str] = Field(default_factory=list)
    is_active: bool = True
    account_status: str = "ACTIVE"
    session_id: str = ""
    org_name: str = "HanaMedia"

    def normalized_roles(self) -> set[str]:
        collected = {self.role.strip().upper()} if self.role else set()
        for r in self.roles:
            if r:
                collected.add(str(r).strip().upper())
        return collected

    def is_super_admin(self, *, provider: str = "hanamedia_api") -> bool:
        """Strictly verify account is active and holds backend-granted SUPER_ADMIN privilege."""
        if not self.is_active:
            return False
        if self.account_status.strip().upper() not in ("ACTIVE", "ENABLED", "OK"):
            return False
        roles = self.normalized_roles()
        if not roles:
            return False
        if provider == "hanapower_supabase":
            return bool(roles & ALLOWED_HANAPOWER_ROLES)
        return bool(roles & ALLOWED_HANAMEDIA_ROLES)


class AuthSession(BaseModel):
    """Active authenticated Super Admin session."""

    user: UserProfile
    access_token: str = Field(repr=False)
    refresh_token: str = Field(default="", repr=False)
    expires_at: datetime
    provider: str = "hanamedia_api"
    verified_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def is_expired(self) -> bool:
        return datetime.now(UTC) >= self.expires_at


class AuthorizationDecision(BaseModel):
    """Server-side authorization verdict for a sensitive operation."""

    allowed: bool
    action: str
    reason: str = ""
    policy_version: str = ""
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
