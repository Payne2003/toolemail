"""Repository layer providing strictly parameterized SQLAlchemy 2.0 data access."""

from app.repositories.audit_repo import AuditRepository
from app.repositories.cloudflare_email_repo import CloudflareEmailRepository
from app.repositories.email_repo import DashboardMetrics, EmailFilter, EmailRepository, PagedEmails
from app.repositories.job_repo import JobRepository
from app.repositories.proxy_repo import ProxyRepository
from app.repositories.settings_repo import SettingsRepository

__all__ = [
    "AuditRepository",
    "CloudflareEmailRepository",
    "DashboardMetrics",
    "EmailFilter",
    "EmailRepository",
    "JobRepository",
    "PagedEmails",
    "ProxyRepository",
    "SettingsRepository",
]
