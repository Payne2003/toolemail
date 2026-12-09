"""ServiceContainer wiring DB, Auth, Repositories, Business Modules, JobManager, and Settings."""

from __future__ import annotations

from app.auth.client import HanaMediaAuthClient
from app.auth.session_manager import AuthSessionManager
from app.config.i18n import I18n
from app.config.settings import AppSettings
from app.core.events import EventBus
from app.core.logging_setup import setup_logging
from app.database.base import DatabaseManager
from app.modules.audit_logs.service import AuditService
from app.modules.cloudflare_email.client import CloudflareEmailClient
from app.modules.cloudflare_email.service import CloudflareEmailService
from app.modules.country_finder.finder import CountryFinderService
from app.modules.domain_finder.crawler import DomainCrawlerService
from app.modules.email_verification.verifier import EmailVerifierService
from app.modules.export_manager.exporter import ExportManagerService
from app.modules.job_manager.manager import JobManagerService
from app.modules.proxy_manager.checker import ProxyManagerService
from app.repositories.audit_repo import AuditRepository
from app.repositories.cloudflare_email_repo import CloudflareEmailRepository
from app.repositories.email_repo import EmailRepository
from app.repositories.job_repo import JobRepository
from app.repositories.proxy_repo import ProxyRepository
from app.repositories.settings_repo import SettingsRepository
from app.security.credential_store import CredentialStore


class ServiceContainer:
    """Single composition root ensuring zero isolated modules and clean lifecycle shutdown."""

    def __init__(
        self,
        settings: AppSettings | None = None,
        *,
        memory_credentials: bool = False,
        allow_loopback_for_tests: bool = False,
    ) -> None:
        self.settings = settings or AppSettings()
        self.logger = setup_logging(self.settings.logs_dir, self.settings.log_level)
        self.event_bus = EventBus()

        self.db = DatabaseManager(self.settings.database_url)
        self.db.init_schema()

        self.credentials = CredentialStore(memory_only=memory_credentials)

        # Repositories
        self.email_repo = EmailRepository(self.db)
        self.proxy_repo = ProxyRepository(self.db, self.credentials)
        self.job_repo = JobRepository(self.db)
        self.audit_repo = AuditRepository(self.db)
        self.cloudflare_email_repo = CloudflareEmailRepository(self.db)
        self.settings_repo = SettingsRepository(self.db)

        # Restore persisted non-secret user preferences
        saved = self.settings_repo.all_values()
        if saved.get("app_language") in ("vi", "en"):
            self.settings.app_language = saved["app_language"]  # type: ignore[assignment]
        if saved.get("app_theme") in ("dark", "light"):
            self.settings.app_theme = saved["app_theme"]  # type: ignore[assignment]
        if saved.get("auth_api_url"):
            self.settings.auth_api_url = saved["auth_api_url"]
        if saved.get("auth_provider") in ("hanamedia_license", "hanamedia_api", "hanapower_supabase"):
            self.settings.auth_provider = saved["auth_provider"]  # type: ignore[assignment]
        if saved.get("cloudflare_default_domain"):
            self.settings.cloudflare_default_domain = saved["cloudflare_default_domain"]
        if saved.get("directory_api_url"):
            self.settings.directory_api_url = saved["directory_api_url"]
        if saved.get("email_verifier_api_url"):
            self.settings.email_verifier_api_url = saved["email_verifier_api_url"]

        I18n.set_language(self.settings.app_language)

        # Authentication & Server-Side RBAC
        self.auth_client = HanaMediaAuthClient(
            self.settings.auth_api_url,
            provider=self.settings.auth_provider,
            supabase_anon_key=self.settings.supabase_anon_key,
            timeout=self.settings.http_timeout_seconds,
            allow_insecure_test_url=self.settings.allow_insecure_test_auth_url or allow_loopback_for_tests,
        )
        self.auth_manager = AuthSessionManager(self.auth_client, self.credentials, self.event_bus)

        # Business Services
        self.audit_service = AuditService(self.audit_repo, self.auth_manager)
        self.cloudflare_client = CloudflareEmailClient(
            timeout=max(15.0, self.settings.http_timeout_seconds),
            allow_insecure_test_url=allow_loopback_for_tests,
        )
        self.cloudflare_email = CloudflareEmailService(
            self.cloudflare_client,
            self.credentials,
            self.auth_manager,
            self.audit_service,
            generated_repo=self.cloudflare_email_repo,
            default_domain=self.settings.cloudflare_default_domain,
        )
        self.crawler = DomainCrawlerService()
        self.country_finder = CountryFinderService(
            self.crawler,
            self.credentials,
            directory_api_url=self.settings.directory_api_url,
            allow_loopback_for_tests=allow_loopback_for_tests,
        )
        self.proxy_manager = ProxyManagerService(
            self.proxy_repo,
            self.auth_manager,
            self.audit_service,
            timeout=min(10.0, self.settings.http_timeout_seconds),
        )
        self.email_verifier = EmailVerifierService(
            self.email_repo,
            self.credentials,
            provider_api_url=self.settings.email_verifier_api_url,
        )
        self.export_manager = ExportManagerService(
            self.email_repo,
            self.auth_manager,
            self.audit_service,
        )
        self.job_manager = JobManagerService(
            job_repo=self.job_repo,
            email_repo=self.email_repo,
            auth=self.auth_manager,
            audit=self.audit_service,
            crawler=self.crawler,
            country_finder=self.country_finder,
            proxy_manager=self.proxy_manager,
            email_verifier=self.email_verifier,
            event_bus=self.event_bus,
            default_concurrency=self.settings.default_concurrency,
        )
        self.job_manager.recover_on_startup()

    def shutdown(self) -> None:
        self.job_manager.shutdown_all()
        self.db.dispose()
