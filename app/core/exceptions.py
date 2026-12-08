"""Typed exception hierarchy for HanaMedia Email Finder Pro."""

from __future__ import annotations


class AppError(Exception):
    """Base exception for application-level errors."""


class ConfigurationError(AppError):
    """Raised when required runtime configuration is missing or invalid."""


class ValidationError(AppError):
    """Raised when user input or external payload fails validation."""


class AuthenticationError(AppError):
    """Raised when login or token validation fails."""


class AuthorizationError(AppError):
    """Raised when the authenticated user lacks required SUPER_ADMIN privilege."""


class SessionRevokedError(AuthorizationError):
    """Raised when an active Super Admin session is revoked or expired."""


class SSRFBlockedError(AppError):
    """Raised when a URL resolves to a blocked internal/private/metadata network or disallowed scheme."""


class ProxyError(AppError):
    """Raised when proxy configuration or connectivity fails."""


class ProxyRequiredError(ProxyError):
    """Raised when a required proxy (e.g. US proxy) is unavailable; prevents fallback to real IP."""


class AccessDeniedBySourceError(AppError):
    """Raised when a target data source rejects access (e.g., HTTP 403/429/robots disallow)."""
