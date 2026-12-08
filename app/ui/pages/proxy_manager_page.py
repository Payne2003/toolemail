"""04. Proxy Manager page (HTTP/HTTPS/SOCKS5, OS keyring auth, health/geo checks, default & country filter)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from app.config.i18n import tr
from app.ui.dialogs.confirm_dialog import confirm_action
from app.ui.dialogs.proxy_dialog import ProxyDialog
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.status_badge import StatusBadge


class ProxyManagerPage(BasePage):
    """Enterprise proxy management with strict fail-closed US enforcement & redacted credential storage."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.add_btn = QPushButton(tr("btn.add"), self)
        self.add_btn.setObjectName("PrimaryButton")
        self.add_btn.clicked.connect(self._on_add)
        self.import_btn = QPushButton(tr("btn.import") + " (TXT/CSV)", self)
        self.import_btn.clicked.connect(self._on_import)
        self.check_all_btn = QPushButton(tr("btn.check_all"), self)
        self.check_all_btn.clicked.connect(self._on_check_all)

        self.header_row.addWidget(self.add_btn)
        self.header_row.addWidget(self.import_btn)
        self.header_row.addWidget(self.check_all_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Country:", self))
        self.country_filter = QComboBox(self)
        self.country_filter.addItems(["ALL", "US", "CA", "GB", "AU", "DE", "FR", "VN"])
        self.country_filter.currentTextChanged.connect(lambda _: self.refresh_data())
        toolbar.addWidget(self.country_filter)

        self.edit_btn = QPushButton(tr("btn.edit"), self)
        self.edit_btn.clicked.connect(self._on_edit)
        self.check_one_btn = QPushButton(tr("btn.check"), self)
        self.check_one_btn.clicked.connect(self._on_check_one)
        self.toggle_btn = QPushButton("Enable / Disable", self)
        self.toggle_btn.clicked.connect(self._on_toggle)
        self.default_btn = QPushButton("Set Default", self)
        self.default_btn.clicked.connect(self._on_set_default)
        self.delete_btn = QPushButton(tr("btn.delete"), self)
        self.delete_btn.setObjectName("DangerButton")
        self.delete_btn.clicked.connect(self._on_delete)

        toolbar.addStretch()
        for btn in (self.edit_btn, self.check_one_btn, self.toggle_btn, self.default_btn, self.delete_btn):
            toolbar.addWidget(btn)
        self.root_layout.addLayout(toolbar)

        self.table = QTableWidget(0, 10, self)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Label", "Endpoint", "Status", "IP", "Country", "State / City", "Latency", "Enabled", "Default"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.root_layout.addWidget(self.table, 1)

        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.proxy_manager"))
        self.subtitle_lbl.setText("HTTP / HTTPS / SOCKS5 • Windows Credential Vault • Strict Fail-Closed US Mode")

    def _selected_proxy_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return int(item.text()) if item else None

    def _on_add(self) -> None:
        dlg = ProxyDialog(parent=self)
        if dlg.exec() != ProxyDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        self.runner.submit(
            lambda: self.container.proxy_manager.add_proxy(**vals),
            on_success=lambda _: (self.refresh_data(), self.notify("Proxy added securely.", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_edit(self) -> None:
        pid = self._selected_proxy_id()
        if pid is None:
            self.notify("Select a proxy first.", "warning")
            return
        rec = self.container.proxy_repo.get_by_id(pid)
        if rec is None:
            return
        dlg = ProxyDialog(proxy=rec, parent=self)
        if dlg.exec() != ProxyDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        self.runner.submit(
            lambda: self.container.proxy_manager.update_proxy(pid, **vals),
            on_success=lambda _: (self.refresh_data(), self.notify("Proxy updated.", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_import(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "Import Proxies", "", "Proxy Files (*.txt *.csv);;All Files (*)")
        if not fp:
            return
        self.runner.submit(
            lambda: self.container.proxy_manager.import_from_file(Path(fp)),
            on_success=lambda count: (self.refresh_data(), self.notify(f"Imported {count} proxies.", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_check_one(self) -> None:
        pid = self._selected_proxy_id()
        if pid is None:
            self.notify("Select a proxy to check.", "warning")
            return
        self.state_banner.show_loading(f"Checking proxy #{pid}...")
        self.runner.submit(
            lambda: self.container.proxy_manager.check_proxy(pid),
            on_success=lambda res: (
                self.state_banner.clear_state(),
                self.refresh_data(),
                self.notify(f"Proxy #{pid}: {res.status.value} ({res.country_code or 'N/A'})", "info"),
            ),
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
        )

    def _on_check_all(self) -> None:
        self.state_banner.show_loading("Checking all configured proxies...")
        self.check_all_btn.setEnabled(False)
        self.runner.submit(
            lambda: self.container.proxy_manager.check_all_proxies(),
            on_success=lambda res: (
                self.state_banner.clear_state(),
                self.refresh_data(),
                self.notify(f"Checked {len(res)} proxy endpoint(s).", "success"),
            ),
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.check_all_btn.setEnabled(True),
        )

    def _on_toggle(self) -> None:
        pid = self._selected_proxy_id()
        if pid is None:
            return
        rec = self.container.proxy_repo.get_by_id(pid)
        if rec is None:
            return
        self.runner.submit(
            lambda: self.container.proxy_manager.update_proxy(pid, enabled=not rec.enabled),
            on_success=lambda _: self.refresh_data(),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_set_default(self) -> None:
        pid = self._selected_proxy_id()
        if pid is None:
            return
        self.runner.submit(
            lambda: self.container.proxy_manager.update_proxy(pid, is_default=True, enabled=True),
            on_success=lambda _: (self.refresh_data(), self.notify(f"Proxy #{pid} set as default.", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_delete(self) -> None:
        pid = self._selected_proxy_id()
        if pid is None:
            return
        if not confirm_action(self, "Delete Proxy", f"Remove proxy #{pid} and wipe its stored password?"):
            return
        self.runner.submit(
            lambda: self.container.proxy_manager.delete_proxy(pid),
            on_success=lambda _: (self.refresh_data(), self.notify("Proxy deleted.", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def refresh_data(self) -> None:
        cc = self.country_filter.currentText()
        proxies = self.container.proxy_manager.list_proxies(country_code="" if cc == "ALL" else cc)
        self.table.setRowCount(len(proxies))
        if not proxies:
            self.state_banner.show_empty("No proxies configured yet. Add or import HTTP/HTTPS/SOCKS5 proxies.")
        else:
            self.state_banner.clear_state()

        for r, p in enumerate(proxies):
            self.table.setItem(r, 0, QTableWidgetItem(str(p.id)))
            self.table.setItem(r, 1, QTableWidgetItem(p.label))
            self.table.setItem(r, 2, QTableWidgetItem(self.container.proxy_repo.masked_endpoint(p)))
            self.table.setCellWidget(r, 3, StatusBadge(p.status, self))
            self.table.setItem(r, 4, QTableWidgetItem(p.external_ip or "-"))
            self.table.setItem(r, 5, QTableWidgetItem(f"{p.country_code} {p.country_name}".strip() or "-"))
            loc = ", ".join(x for x in (p.state, p.city) if x)
            self.table.setItem(r, 6, QTableWidgetItem(loc or "-"))
            self.table.setItem(r, 7, QTableWidgetItem(f"{p.latency_ms:.0f} ms" if p.latency_ms is not None else "-"))
            self.table.setItem(r, 8, QTableWidgetItem("Yes" if p.enabled else "No"))
            self.table.setItem(r, 9, QTableWidgetItem("★" if p.is_default else ""))
