"""Add/Edit Proxy modal dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config.i18n import tr
from app.models.proxy import ProxyRecord


class ProxyDialog(QDialog):
    """Dialog for creating or updating an HTTP/HTTPS/SOCKS5 proxy entry."""

    def __init__(self, proxy: ProxyRecord | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Proxy" if proxy else "Add Proxy")
        self.setMinimumWidth(420)

        root = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.label_edit = QLineEdit(proxy.label if proxy else "", self)
        self.label_edit.setPlaceholderText("US East Residential #1")

        self.scheme_combo = QComboBox(self)
        self.scheme_combo.addItems(["http", "https", "socks5"])
        if proxy:
            idx = self.scheme_combo.findText(proxy.scheme)
            if idx >= 0:
                self.scheme_combo.setCurrentIndex(idx)

        self.host_edit = QLineEdit(proxy.host if proxy else "", self)
        self.host_edit.setPlaceholderText("proxy.provider.com or 203.0.113.10")

        self.port_spin = QSpinBox(self)
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(proxy.port if proxy else 8080)

        self.username_edit = QLineEdit(proxy.username if proxy else "", self)
        self.password_edit = QLineEdit(self)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("(leave blank to keep existing)" if proxy else "")

        self.country_edit = QLineEdit(proxy.country_code if proxy else "", self)
        self.country_edit.setPlaceholderText("US, CA, GB, VN (optional)")

        self.static_check = QCheckBox("Static Proxy", self)
        self.static_check.setChecked(proxy.is_static if proxy else True)
        self.enabled_check = QCheckBox("Enabled", self)
        self.enabled_check.setChecked(proxy.enabled if proxy else True)
        self.default_check = QCheckBox("Set as Default Proxy", self)
        self.default_check.setChecked(proxy.is_default if proxy else False)

        form.addRow("Label", self.label_edit)
        form.addRow("Protocol", self.scheme_combo)
        form.addRow("Host", self.host_edit)
        form.addRow("Port", self.port_spin)
        form.addRow("Username", self.username_edit)
        form.addRow("Password (OS Vault)", self.password_edit)
        form.addRow("Country Code", self.country_edit)
        form.addRow("", self.static_check)
        form.addRow("", self.enabled_check)
        form.addRow("", self.default_check)
        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        cancel_btn = QPushButton(tr("btn.cancel"), self)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton(tr("btn.save"), self)
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._validate_and_accept)
        row.addWidget(cancel_btn)
        row.addWidget(save_btn)
        root.addLayout(row)

    def _validate_and_accept(self) -> None:
        if not self.host_edit.text().strip():
            self.host_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict:
        data = {
            "label": self.label_edit.text().strip(),
            "scheme": self.scheme_combo.currentText(),
            "host": self.host_edit.text().strip(),
            "port": self.port_spin.value(),
            "username": self.username_edit.text().strip(),
            "country_code": self.country_edit.text().strip().upper(),
            "is_static": self.static_check.isChecked(),
            "enabled": self.enabled_check.isChecked(),
            "is_default": self.default_check.isChecked(),
        }
        if self.password_edit.text():
            data["password"] = self.password_edit.text()
        return data
