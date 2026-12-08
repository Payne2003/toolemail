"""Super Admin authentication dialog integrating strictly with official HanaMedia backend API."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.config.i18n import tr
from app.services.container import ServiceContainer
from app.workers.qt_workers import AsyncTaskRunner


class LoginDialog(QDialog):
    """Fail-closed Super Admin login modal — never permits offline bypass or non-SUPER_ADMIN roles."""

    def __init__(self, container: ServiceContainer, runner: AsyncTaskRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._container = container
        self._runner = runner
        self.setWindowTitle(tr("auth.login_title"))
        self.setMinimumWidth(460)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)

        title = QLabel(tr("auth.login_title"), self)
        title.setObjectName("PageTitle")
        subtitle = QLabel(tr("auth.login_subtitle"), self)
        subtitle.setObjectName("PageSubtitle")
        subtitle.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(subtitle)

        card = QFrame(self)
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(10)

        self.api_url_edit = QLineEdit(container.settings.auth_api_url, self)
        self.api_url_edit.setPlaceholderText("https://auth.hanamedia.vn")

        self.provider_combo = QComboBox(self)
        self.provider_combo.addItem("HanaMedia Official Auth API", "hanamedia_api")
        self.provider_combo.addItem("HanaPower Supabase Auth", "hanapower_supabase")
        idx = self.provider_combo.findData(container.settings.auth_provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)

        self.email_edit = QLineEdit(self)
        self.email_edit.setPlaceholderText("superadmin@hanamedia.vn")

        self.password_edit = QLineEdit(self)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("••••••••••••")
        self.password_edit.returnPressed.connect(self._on_submit)

        form.addRow(tr("auth.api_url"), self.api_url_edit)
        form.addRow(tr("auth.provider"), self.provider_combo)
        form.addRow(tr("auth.email"), self.email_edit)
        form.addRow(tr("auth.password"), self.password_edit)
        root.addWidget(card)

        self.error_lbl = QLabel("", self)
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setStyleSheet("color: #F87171; font-size: 12px;")
        self.error_lbl.hide()
        root.addWidget(self.error_lbl)

        if not container.settings.auth_api_url:
            self.error_lbl.setText(tr("auth.api_not_configured"))
            self.error_lbl.show()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.cancel_btn = QPushButton(tr("btn.cancel"), self)
        self.cancel_btn.clicked.connect(self.reject)
        self.login_btn = QPushButton(tr("auth.sign_in"), self)
        self.login_btn.setObjectName("PrimaryButton")
        self.login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.login_btn.clicked.connect(self._on_submit)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.login_btn)
        root.addLayout(btn_row)

    def _on_submit(self) -> None:
        api_url = self.api_url_edit.text().strip()
        provider = str(self.provider_combo.currentData())
        email = self.email_edit.text().strip()
        password = self.password_edit.text()

        if not api_url:
            self._show_error(tr("auth.api_not_configured"))
            return
        if not email or not password:
            self._show_error("Email and password are required.")
            return

        self._container.auth_manager.reconfigure_client(api_url, provider=provider)
        self._container.settings.auth_api_url = api_url
        self._container.settings.auth_provider = provider  # type: ignore[assignment]
        self._container.settings_repo.set_value("auth_api_url", api_url)
        self._container.settings_repo.set_value("auth_provider", provider)

        self.login_btn.setEnabled(False)
        self.error_lbl.hide()

        self._runner.submit(
            lambda: self._container.auth_manager.login(email, password),
            on_success=self._on_login_success,
            on_error=self._on_login_error,
            on_done=lambda: self.login_btn.setEnabled(True),
        )

    def _on_login_success(self, _session) -> None:
        self._container.audit_service.log("auth.login", status="SUCCESS", details="Super Admin authenticated")
        self.password_edit.clear()
        self.accept()

    def _on_login_error(self, message: str) -> None:
        self._container.audit_service.log("auth.login", status="DENIED", details=message)
        self._show_error(message)

    def _show_error(self, msg: str) -> None:
        self.error_lbl.setText(msg)
        self.error_lbl.show()
