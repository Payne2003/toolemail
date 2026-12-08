"""09. Settings page (Theme, Language, Auth API, Licensed Integrations, Limits & Retention)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.auth.models import SensitiveAction
from app.config.i18n import tr
from app.ui.pages.base_page import BasePage


class SettingsPage(BasePage):
    """Runtime settings persisted cleanly (non-secrets in SQLite, API keys in OS CredentialStore)."""

    theme_changed = Signal(str)
    language_changed = Signal(str)

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.save_btn = QPushButton(tr("btn.save"), self)
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self._on_save)
        self.header_row.addWidget(self.save_btn)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # Appearance & Language
        ui_card = QFrame(self)
        ui_card.setObjectName("Card")
        ui_form = QFormLayout(ui_card)
        ui_form.setContentsMargins(16, 14, 16, 14)

        self.theme_combo = QComboBox(self)
        self.theme_combo.addItem("Dark Mode", "dark")
        self.theme_combo.addItem("Light Mode", "light")
        self.theme_combo.setCurrentIndex(0 if container.settings.app_theme == "dark" else 1)

        self.lang_combo = QComboBox(self)
        self.lang_combo.addItem("Tiếng Việt", "vi")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.setCurrentIndex(0 if container.settings.app_language == "vi" else 1)

        ui_form.addRow(tr("btn.theme"), self.theme_combo)
        ui_form.addRow(tr("btn.language"), self.lang_combo)
        layout.addWidget(ui_card)

        # Auth & Licensed Integrations
        api_card = QFrame(self)
        api_card.setObjectName("Card")
        api_form = QFormLayout(api_card)
        api_form.setContentsMargins(16, 14, 16, 14)

        self.auth_url_edit = QLineEdit(container.settings.auth_api_url, self)
        self.auth_provider_combo = QComboBox(self)
        self.auth_provider_combo.addItem("HanaMedia Super Admin Key (Ed25519 + Live Revocation)", "hanamedia_license")
        self.auth_provider_combo.addItem("HanaPower Supabase Auth (system_admin)", "hanapower_supabase")
        self.auth_provider_combo.addItem("HanaMedia Official Auth REST API", "hanamedia_api")
        idx = self.auth_provider_combo.findData(container.settings.auth_provider)
        if idx >= 0:
            self.auth_provider_combo.setCurrentIndex(idx)

        self.dir_api_edit = QLineEdit(container.settings.directory_api_url, self)
        self.dir_key_edit = QLineEdit(self)
        self.dir_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.dir_key_edit.setPlaceholderText("(stored securely in OS Credential Vault)")

        self.ver_api_edit = QLineEdit(container.settings.email_verifier_api_url, self)
        self.ver_key_edit = QLineEdit(self)
        self.ver_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ver_key_edit.setPlaceholderText("(stored securely in OS Credential Vault)")

        api_form.addRow("HanaMedia Auth API URL", self.auth_url_edit)
        api_form.addRow("Auth Provider", self.auth_provider_combo)
        api_form.addRow("Licensed Directory API URL", self.dir_api_edit)
        api_form.addRow("Directory API Key", self.dir_key_edit)
        api_form.addRow("Licensed Email Verifier API URL", self.ver_api_edit)
        api_form.addRow("Email Verifier API Key", self.ver_key_edit)
        layout.addWidget(api_card)

        # Limits & Retention
        lim_card = QFrame(self)
        lim_card.setObjectName("Card")
        lim_form = QFormLayout(lim_card)
        lim_form.setContentsMargins(16, 14, 16, 14)

        self.concurrency_spin = QSpinBox(self)
        self.concurrency_spin.setRange(1, 20)
        self.concurrency_spin.setValue(container.settings.default_concurrency)

        self.rate_spin = QDoubleSpinBox(self)
        self.rate_spin.setRange(0.2, 20.0)
        self.rate_spin.setValue(container.settings.default_rate_limit_rps)

        self.retention_spin = QSpinBox(self)
        self.retention_spin.setRange(7, 3650)
        self.retention_spin.setValue(container.settings.data_retention_days)

        self.playwright_chk = QCheckBox("Enable optional Playwright dynamic page rendering (when installed)", self)
        self.playwright_chk.setChecked(container.settings.enable_playwright)

        lim_form.addRow("Default Concurrency", self.concurrency_spin)
        lim_form.addRow("Default Rate Limit (req/s)", self.rate_spin)
        lim_form.addRow("Data Retention (days)", self.retention_spin)
        lim_form.addRow("", self.playwright_chk)
        layout.addWidget(lim_card)
        layout.addStretch()

        scroll.setWidget(body)
        self.root_layout.addWidget(scroll, 1)
        self.retranslate()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.settings"))
        self.subtitle_lbl.setText("Theme, localization, official API endpoints, and operational limits")
        self.save_btn.setText(tr("btn.save"))

    def _on_save(self) -> None:
        theme = str(self.theme_combo.currentData())
        lang = str(self.lang_combo.currentData())
        auth_url = self.auth_url_edit.text().strip()
        provider = str(self.auth_provider_combo.currentData())
        dir_url = self.dir_api_edit.text().strip()
        dir_key = self.dir_key_edit.text()
        ver_url = self.ver_api_edit.text().strip()
        ver_key = self.ver_key_edit.text()

        async def _persist():
            await self.container.auth_manager.require_server_authorization(
                SensitiveAction.SETTINGS_UPDATE, {"theme": theme, "lang": lang}
            )
            s = self.container.settings
            s.app_theme = theme  # type: ignore[assignment]
            s.app_language = lang  # type: ignore[assignment]
            s.auth_api_url = auth_url
            s.auth_provider = provider  # type: ignore[assignment]
            s.directory_api_url = dir_url
            s.email_verifier_api_url = ver_url
            s.default_concurrency = self.concurrency_spin.value()
            s.default_rate_limit_rps = self.rate_spin.value()
            s.data_retention_days = self.retention_spin.value()
            s.enable_playwright = self.playwright_chk.isChecked()

            repo = self.container.settings_repo
            repo.set_value("app_theme", theme)
            repo.set_value("app_language", lang)
            repo.set_value("auth_api_url", auth_url)
            repo.set_value("auth_provider", provider)
            repo.set_value("directory_api_url", dir_url)
            repo.set_value("email_verifier_api_url", ver_url)

            self.container.auth_manager.reconfigure_client(auth_url, provider=provider)
            self.container.country_finder.set_directory_config(dir_url, dir_key if dir_key else None)
            self.container.email_verifier.set_provider_config(ver_url, ver_key if ver_key else None)
            self.container.job_manager.default_concurrency = s.default_concurrency
            self.container.audit_service.log("settings.update", details=f"theme={theme}, lang={lang}")
            return theme, lang

        self.runner.submit(
            _persist,
            on_success=lambda res: (
                self.dir_key_edit.clear(),
                self.ver_key_edit.clear(),
                self.theme_changed.emit(res[0]),
                self.language_changed.emit(res[1]),
                self.notify("Settings saved securely.", "success"),
            ),
            on_error=lambda err: self.notify(err, "error"),
        )
