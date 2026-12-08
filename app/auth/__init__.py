"""Super Admin authentication and server-side RBAC enforcement for HanaMedia."""

from app.auth.client import HanaMediaAuthClient
from app.auth.hanamedia_license import (
    HANAMEDIA_DEFAULT_REVOCATION_URL,
    HANAMEDIA_TRUSTED_PUBLIC_KEYS,
    verify_hana1_super_admin_license,
    verify_hanarev1,
    verify_super_admin_signing_key,
)
from app.auth.models import (
    ALLOWED_HANAMEDIA_ROLES,
    DISALLOWED_ROLES,
    AuthorizationDecision,
    AuthSession,
    SensitiveAction,
    UserProfile,
)
from app.auth.session_manager import AuthSessionManager

__all__ = [
    "ALLOWED_HANAMEDIA_ROLES",
    "DISALLOWED_ROLES",
    "HANAMEDIA_DEFAULT_REVOCATION_URL",
    "HANAMEDIA_TRUSTED_PUBLIC_KEYS",
    "AuthSession",
    "AuthSessionManager",
    "AuthorizationDecision",
    "HanaMediaAuthClient",
    "SensitiveAction",
    "UserProfile",
    "verify_hana1_super_admin_license",
    "verify_hanarev1",
    "verify_super_admin_signing_key",
]
