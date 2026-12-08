"""MainWindow assembling collapsible sidebar, top bar, all 10 pages, session guard, and clean shutdown."""

from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, APP_VERSION
from app.config.i18n import I18n, tr
from app.services.container import ServiceContainer
from app.ui.dialogs.login_dialog import LoginDialog
from app.ui.pages import (
    AuditLogsPage,
    CloudflareEmailPage,
    CountryFinderPage,
    DashboardPage,
    DatabasePage,
    DomainFinderPage,
    EmailVerifyPage,
    ExportPage,
    JobManagerPage,
    ProxyManagerPage,
    SettingsPage,
)
from app.ui.themes.theme_manager import ThemeManager
from app.ui.widgets.sidebar import SidebarWidget
from app.ui.widgets.toast import ToastManager
from app.utils.icons import app_icon, svg_icon
from app.workers.qt_workers import AsyncTaskRunner


class MainWindow(QMainWindow):
    """Primary responsive, high-DPI Modern SaaS desktop window for Super Admin."""

    session_revoked_signal = Signal(str)
    job_updated_signal = Signal()

    def __init__(
        self,
        container: ServiceContainer,
        runner: AsyncTaskRunner,
        theme_manager: ThemeManager,
    ) -> None:
        super().__init__()
        self.container = container
        self.runner = runner
        self.theme_manager = theme_manager

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setWindowIcon(app_icon())
        self.resize(1360, 860)
        self.setMinimumSize(1024, 680)

        central = QWidget(self)
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.sidebar = SidebarWidget(self)
        self.sidebar.page_selected.connect(self.switch_page)
        outer.addWidget(self.sidebar)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)

        # Top header bar
        topbar = QFrame(self)
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(56)
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(18, 8, 18, 8)
        tb.setSpacing(10)

        self.user_badge = QLabel("", self)
        self.user_badge.setStyleSheet("font-weight: 600; font-size: 13px;")
        tb.addWidget(self.user_badge)
        tb.addStretch()

        self.lang_btn = QPushButton("VI / EN", self)
        self.lang_btn.clicked.connect(self.toggle_language)

        self.theme_btn = QPushButton("", self)
        self.theme_btn.clicked.connect(self.toggle_theme)

        self.logout_btn = QPushButton(tr("auth.sign_out"), self)
        self.logout_btn.setIcon(svg_icon("logout", "#EF4444", 15))
        self.logout_btn.setObjectName("DangerButton")
        self.logout_btn.clicked.connect(self._on_logout)

        tb.addWidget(self.lang_btn)
        tb.addWidget(self.theme_btn)
        tb.addWidget(self.logout_btn)
        right.addWidget(topbar)

        # Stacked content area
        self.stack = QStackedWidget(self)
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)

        self.toast = ToastManager(self)

        # Register all 10 functional pages
        self.pages = {
            "dashboard": DashboardPage(container, runner, self.show_toast, self),
            "domain_finder": DomainFinderPage(container, runner, self.show_toast, self),
            "country_finder": CountryFinderPage(container, runner, self.show_toast, self),
            "proxy_manager": ProxyManagerPage(container, runner, self.show_toast, self),
            "email_verify": EmailVerifyPage(container, runner, self.show_toast, self),
            "database": DatabasePage(container, runner, self.show_toast, self),
            "job_manager": JobManagerPage(container, runner, self.show_toast, self),
            "export": ExportPage(container, runner, self.show_toast, self),
            "cloudflare_email": CloudflareEmailPage(container, runner, self.show_toast, self),
            "settings": SettingsPage(container, runner, self.show_toast, self),
            "audit_logs": AuditLogsPage(container, runner, self.show_toast, self),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        # Cross-page integrations
        self.pages["database"].export_selected_requested.connect(self._open_export_for_selected)
        self.pages["settings"].theme_changed.connect(self.apply_theme)
        self.pages["settings"].language_changed.connect(self.apply_language)

        # Reactive EventBus hooks (marshaled to GUI thread via Qt Signals)
        self.session_revoked_signal.connect(self._handle_revocation_ui)
        self.job_updated_signal.connect(self._on_job_event)
        container.event_bus.subscribe(
            "auth.revoked", lambda payload: self.session_revoked_signal.emit(str(payload.get("reason") or ""))
        )
        container.event_bus.subscribe("job.updated", lambda _p: self.job_updated_signal.emit())

        # Periodic server-side Super Admin session heartbeat
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(max(15, container.settings.session_verify_interval) * 1000)
        self._heartbeat.timeout.connect(self._verify_session_heartbeat)
        self._heartbeat.start()

        self._update_user_badge()
        self._update_theme_button()
        self.retranslate_all()
        self.switch_page("dashboard")

    def show_toast(self, message: str, level: str = "info") -> None:
        self.toast.show_toast(message, level=level)

    def switch_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        self.sidebar.select_page(key, emit=False)
        page.refresh_data()

    def _open_export_for_selected(self, ids: list[int]) -> None:
        export_page: ExportPage = self.pages["export"]  # type: ignore[assignment]
        export_page.set_selected_ids(ids)
        self.switch_page("export")

    def _on_job_event(self) -> None:
        current = self.stack.currentWidget()
        if current in (self.pages["dashboard"], self.pages["job_manager"]):
            current.refresh_data()  # type: ignore[union-attr]

    def _update_user_badge(self) -> None:
        user = self.container.auth_manager.current_user
        if user:
            self.user_badge.setText(f"● SUPER ADMIN: {user.full_name or user.email} ({user.email})")
        else:
            self.user_badge.setText("○ Unauthenticated")

    def _update_theme_button(self) -> None:
        is_dark = self.theme_manager.mode == "dark"
        self.theme_btn.setIcon(svg_icon("sun" if is_dark else "moon", "#94A3B8", 15))
        self.theme_btn.setText("Light" if is_dark else "Dark")

    def apply_theme(self, mode: str) -> None:
        qss = self.theme_manager.set_mode("light" if mode == "light" else "dark")
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(qss)  # type: ignore[attr-defined]
        self._update_theme_button()

    def toggle_theme(self) -> None:
        new_mode = "light" if self.theme_manager.mode == "dark" else "dark"
        self.container.settings.app_theme = new_mode  # type: ignore[assignment]
        self.container.settings_repo.set_value("app_theme", new_mode)
        self.apply_theme(new_mode)

    def apply_language(self, lang: str) -> None:
        code = "en" if lang == "en" else "vi"
        I18n.set_language(code)
        self.container.settings.app_language = code  # type: ignore[assignment]
        self.container.settings_repo.set_value("app_language", code)
        self.retranslate_all()

    def toggle_language(self) -> None:
        self.apply_language("en" if I18n.language() == "vi" else "vi")

    def retranslate_all(self) -> None:
        self.sidebar.retranslate()
        self.logout_btn.setText(tr("auth.sign_out"))
        self.lang_btn.setText("EN" if I18n.language() == "vi" else "VI")
        for page in self.pages.values():
            page.retranslate()

    def _verify_session_heartbeat(self) -> None:
        if not self.container.auth_manager.is_authenticated:
            return
        self.runner.submit(
            lambda: self.container.auth_manager.verify_or_refresh(),
            on_success=lambda _u: self._update_user_badge(),
            on_error=lambda err: self.session_revoked_signal.emit(err),
        )

    def _handle_revocation_ui(self, reason: str) -> None:
        self._heartbeat.stop()
        self._update_user_badge()
        QMessageBox.warning(
            self,
            "Session Revoked",
            f"{tr('auth.session_revoked')}\n\nDetail: {reason}",
        )
        dlg = LoginDialog(self.container, self.runner, parent=self)
        if dlg.exec() == LoginDialog.DialogCode.Accepted:
            self._update_user_badge()
            self._heartbeat.start()
        else:
            self.close()

    def _on_logout(self) -> None:
        self._heartbeat.stop()
        self.container.job_manager.shutdown_all()
        self.runner.submit(
            lambda: self.container.auth_manager.logout(),
            on_done=self._after_logout,
        )

    def _after_logout(self) -> None:
        self._update_user_badge()
        dlg = LoginDialog(self.container, self.runner, parent=self)
        if dlg.exec() == LoginDialog.DialogCode.Accepted:
            self._update_user_badge()
            self._heartbeat.start()
        else:
            self.close()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.toast.isVisible():
            self.toast._reposition()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._heartbeat.stop()
        self.container.shutdown()
        self.runner.wait_for_shutdown(timeout_ms=4000)
        super().closeEvent(event)
