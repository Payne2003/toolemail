"""All 11 desktop UI pages."""

from app.ui.pages.audit_logs_page import AuditLogsPage
from app.ui.pages.cloudflare_email_page import CloudflareEmailPage
from app.ui.pages.country_finder_page import CountryFinderPage
from app.ui.pages.dashboard_page import DashboardPage
from app.ui.pages.database_page import DatabasePage
from app.ui.pages.domain_finder_page import DomainFinderPage
from app.ui.pages.email_verify_page import EmailVerifyPage
from app.ui.pages.export_page import ExportPage
from app.ui.pages.job_manager_page import JobManagerPage
from app.ui.pages.proxy_manager_page import ProxyManagerPage
from app.ui.pages.settings_page import SettingsPage

__all__ = [
    "AuditLogsPage",
    "CloudflareEmailPage",
    "CountryFinderPage",
    "DashboardPage",
    "DatabasePage",
    "DomainFinderPage",
    "EmailVerifyPage",
    "ExportPage",
    "JobManagerPage",
    "ProxyManagerPage",
    "SettingsPage",
]
