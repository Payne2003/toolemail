"""Super Admin authentication dialog supporting real HanaMedia Ed25519, HanaPower Supabase, and Auth REST API."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.auth.hanamedia_license import HANAMEDIA_DEFAULT_REVOCATION_URL
from app.config.i18n import tr
from app.services.container import ServiceContainer
from app.workers.qt_workers import AsyncTaskRunner


class LoginDialog(QDialog):
    """Fail-closed Super Admin login modal auto-configured to HanaMedia's real authentication endpoints."""

    def __init__(self, container: ServiceContainer, runner: AsyncTaskRunner, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._container = container
        self._runner = runner
        self.setWindowTitle(tr("auth.login_title"))
        self.setMinimumWidth(520)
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
        self._form = QFormLayout(card)
        self._form.setContentsMargins(16, 16, 16, 16)
        self._form.setSpacing(10)

        self.provider_combo = QComboBox(self)
        self.provider_combo.addItem("HanaMedia Super Admin Key (Ed25519 + Live Revocation)", "hanamedia_license")
        self.provider_combo.addItem("HanaPower Supabase Auth (system_admin)", "hanapower_supabase")
        self.provider_combo.addItem("HanaMedia Official Auth REST API", "hanamedia_api")
        idx = self.provider_combo.findData(container.settings.auth_provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)

        self.api_url_edit = QLineEdit(container.settings.auth_api_url, self)

        self.anon_key_lbl = QLabel(tr("auth.anon_key"), self)
        self.anon_key_edit = QLineEdit(container.auth_client.supabase_anon_key, self)
        self.anon_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.anon_key_edit.setPlaceholderText("eyJhbGciOi... (stored in OS Credential Vault)")

        self.email_lbl = QLabel(tr("auth.email"), self)
        self.email_edit = QLineEdit(self)
        self.email_edit.setPlaceholderText("superadmin@hanamedia.vn")

        self.password_lbl = QLabel(tr("auth.password"), self)
        pwd_row = QHBoxLayout()
        pwd_row.setContentsMargins(0, 0, 0, 0)
        pwd_row.setSpacing(6)
        self.password_edit = QLineEdit(self)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.returnPressed.connect(self._on_submit)
        self.browse_key_btn = QPushButton("signing.key...", self)
        self.browse_key_btn.clicked.connect(self._on_browse_signing_key)
        pwd_row.addWidget(self.password_edit, 1)
        pwd_row.addWidget(self.browse_key_btn)
        self._pwd_container = QWidget(self)
        self._pwd_container.setLayout(pwd_row)

        self._form.addRow(tr("auth.provider"), self.provider_combo)
        self._form.addRow(tr("auth.api_url"), self.api_url_edit)
        self._form.addRow(self.anon_key_lbl, self.anon_key_edit)
        self._form.addRow(self.email_lbl, self.email_edit)
        self._form.addRow(self.password_lbl, self._pwd_container)
        root.addWidget(card)

        self.mode_hint_lbl = QLabel("", self)
        self.mode_hint_lbl.setObjectName("MutedNote")
        self.mode_hint_lbl.setWordWrap(True)
        root.addWidget(self.mode_hint_lbl)

        self.error_lbl = QLabel("", self)
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setStyleSheet("color: #F87171; font-size: 12px;")
        self.error_lbl.hide()
        root.addWidget(self.error_lbl)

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

        self._on_provider_changed()

    def _on_provider_changed(self) -> None:
        provider = str(self.provider_combo.currentData())
        is_license = provider == "hanamedia_license"
        is_supabase = provider == "hanapower_supabase"

        self.anon_key_lbl.setVisible(is_supabase)
        self.anon_key_edit.setVisible(is_supabase)
        self.browse_key_btn.setVisible(is_license)

        if is_license:
            if not self.api_url_edit.text().strip() or self.api_url_edit.text().strip() == "https://hanapower.lan":
                self.api_url_edit.setText(HANAMEDIA_DEFAULT_REVOCATION_URL)
            self.api_url_edit.setPlaceholderText(HANAMEDIA_DEFAULT_REVOCATION_URL)
            self.email_lbl.setText("Email Super Admin (tùy chọn)")
            self.password_lbl.setText(tr("auth.license_key"))
            self.password_edit.setPlaceholderText("Dán key HANA1.* (role=super_admin) hoặc chọn file signing.key")
            self.mode_hint_lbl.setText(
                "Xác thực trực tiếp bằng khóa gốc Ed25519 của Payne2003/hanamedia "
                "(kid=7e4f8d231675) và kiểm tra danh sách thu hồi HANAREV1 trực tuyến qua HTTPS."
            )
        elif is_supabase:
            if self.api_url_edit.text().strip() == HANAMEDIA_DEFAULT_REVOCATION_URL:
                self.api_url_edit.setText("https://hanapower.lan")
            self.api_url_edit.setPlaceholderText("https://<project-ref>.supabase.co hoặc https://hanapower.lan")
            self.email_lbl.setText(tr("auth.email"))
            self.password_lbl.setText(tr("auth.password"))
            self.password_edit.setPlaceholderText("••••••••••••")
            self.mode_hint_lbl.setText(
                "Kết nối trực tiếp tới HanaPower (Payne2003/hanapower) qua /auth/v1/token và RPC get_my_context. "
                "Chỉ cho phép tài khoản có quyền system_admin / super_admin đang hoạt động."
            )
        else:
            if self.api_url_edit.text().strip() == HANAMEDIA_DEFAULT_REVOCATION_URL:
                self.api_url_edit.clear()
            self.api_url_edit.setPlaceholderText("https://<your-hanamedia-auth-api>")
            self.email_lbl.setText(tr("auth.email"))
            self.password_lbl.setText(tr("auth.password"))
            self.password_edit.setPlaceholderText("••••••••••••")
            self.mode_hint_lbl.setText(
                "Kết nối HanaMedia Official Auth REST API (/api/v1/auth/login, /me, /refresh, /authorize). "
                "Chỉ chấp nhận role SUPER_ADMIN."
            )

        self.error_lbl.hide()

    def _on_browse_signing_key(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(
            self,
            "Select HanaMedia Super Admin signing.key",
            "",
            "Key Files (*.key *.pem *.txt);;All Files (*)",
        )
        if fp:
            self.password_edit.setText(fp)

    def _on_submit(self) -> None:
        api_url = self.api_url_edit.text().strip()
        provider = str(self.provider_combo.currentData())
        anon_key = self.anon_key_edit.text().strip()
        email = self.email_edit.text().strip()
        password = self.password_edit.text()

        if not api_url:
            self._show_error(tr("auth.api_not_configured"))
            return
        if provider == "hanamedia_license":
            if not password.strip():
                self._show_error("Please enter a HanaMedia Super Admin key (HANA1.*) or select signing.key.")
                return
        else:
            if not email or not password:
                self._show_error("Email and password are required.")
                return
            if provider == "hanapower_supabase" and not anon_key:
                self._show_error("Supabase Anon Key is required for HanaPower Supabase Auth.")
                return

        self._container.auth_manager.reconfigure_client(
            api_url,
            provider=provider,
            supabase_anon_key=anon_key if provider == "hanapower_supabase" else None,
        )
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
