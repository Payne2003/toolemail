"""11. Cloudflare Email Manager page for xaykenhyoutube.vn & authorized Cloudflare domains."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config.i18n import tr
from app.modules.cloudflare_email.models import (
    CloudflareDomainOverview,
    DestinationAddress,
    EmailRoutingLogEntry,
    RoutingRule,
)
from app.ui.dialogs.confirm_dialog import confirm_action
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.stat_card import StatCard
from app.ui.widgets.status_badge import StatusBadge


class CloudflareEmailPage(BasePage):
    """Cloudflare Email Routing console for xaykenhyoutube.vn (least-privilege API Token in OS Vault).

    Strictly manages Cloudflare Email Routing only — never automates Google or YouTube account creation.
    """

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)
        self._overview: CloudflareDomainOverview | None = None
        self._rules: list[RoutingRule] = []
        self._destinations: list[DestinationAddress] = []
        self._logs: list[EmailRoutingLogEntry] = []

        self.sync_btn = QPushButton("Check Domain & Sync", self)
        self.sync_btn.setObjectName("PrimaryButton")
        self.sync_btn.clicked.connect(self._on_sync_all)

        self.export_btn = QPushButton("Export Excel (.xlsx)", self)
        self.export_btn.clicked.connect(self._on_export_excel)

        self.header_row.addWidget(self.export_btn)
        self.header_row.addWidget(self.sync_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        # Connection & Least-Privilege API Token Card
        conn_card = QFrame(self)
        conn_card.setObjectName("Card")
        cg = QGridLayout(conn_card)
        cg.setContentsMargins(14, 12, 14, 12)
        cg.setSpacing(10)

        self.domain_edit = QLineEdit(container.cloudflare_email.default_domain, self)
        self.domain_edit.setPlaceholderText("xaykenhyoutube.vn")

        self.token_edit = QLineEdit(self)
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText(
            "Token saved in Windows Credential Vault (enter new token to update)"
            if container.cloudflare_email.has_token()
            else "Paste least-privilege Cloudflare Scoped API Token..."
        )

        self.save_token_btn = QPushButton("Save & Verify Token", self)
        self.save_token_btn.clicked.connect(self._on_save_token)
        self.clear_token_btn = QPushButton("Clear Token", self)
        self.clear_token_btn.setObjectName("DangerButton")
        self.clear_token_btn.clicked.connect(self._on_clear_token)

        cg.addWidget(QLabel("Managed Domain:", self), 0, 0)
        cg.addWidget(self.domain_edit, 0, 1)
        cg.addWidget(QLabel("Cloudflare API Token:", self), 0, 2)
        cg.addWidget(self.token_edit, 0, 3)
        cg.addWidget(self.save_token_btn, 0, 4)
        cg.addWidget(self.clear_token_btn, 0, 5)
        self.root_layout.addWidget(conn_card)

        policy_note = QLabel(
            "Least-Privilege Token Scopes: Zone:Read, DNS:Read, Email Routing Rules:Edit, "
            "Email Routing Addresses:Edit, Analytics:Read (Logs). API Token is stored ONLY in OS Credential Vault. "
            "Compliance: Manages Cloudflare Email Routing only — does NOT create Google or YouTube accounts.",
            self,
        )
        policy_note.setObjectName("MutedNote")
        policy_note.setWordWrap(True)
        self.root_layout.addWidget(policy_note)

        # KPI Status Strip
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.zone_card = StatCard("Zone Status", "—", "#38BDF8", self)
        self.routing_card = StatCard("Email Routing", "—", "#10B981", self)
        self.rules_card = StatCard("Forwarding Rules", "0", "#6366F1", self)
        self.dest_card = StatCard("Verified Destinations", "0", "#22C55E", self)
        self.dns_card = StatCard("Required DNS Records", "0", "#F59E0B", self)
        for c in (self.zone_card, self.routing_card, self.rules_card, self.dest_card, self.dns_card):
            kpi_row.addWidget(c)
        self.root_layout.addLayout(kpi_row)

        # 4 Tabs: Rules & Create Forwarding | Destinations | Domain & DNS | Logs
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_rules_tab(), "Forwarding & Routing Rules")
        self.tabs.addTab(self._build_destinations_tab(), "Destination Addresses")
        self.tabs.addTab(self._build_dns_tab(), "Domain & DNS Status")
        self.tabs.addTab(self._build_logs_tab(), "Email Routing Logs")
        self.root_layout.addWidget(self.tabs, 1)

        self.retranslate()

    def _build_rules_tab(self) -> QWidget:
        w = QWidget(self)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Create Forwarding Email Form
        form_row = QHBoxLayout()
        self.prefix_edit = QLineEdit(self)
        self.prefix_edit.setPlaceholderText("alias (e.g. contact, admin, support)")
        self.at_domain_lbl = QLabel(f"@{self.domain_edit.text().strip() or 'xaykenhyoutube.vn'}", self)
        self.domain_edit.textChanged.connect(
            lambda t: self.at_domain_lbl.setText(f"@{t.strip() or 'xaykenhyoutube.vn'}")
        )
        self.dest_combo = QComboBox(self)
        self.dest_combo.setEditable(True)
        self.dest_combo.setMinimumWidth(220)
        self.dest_combo.setPlaceholderText("Verified destination email")
        self.rule_name_edit = QLineEdit(self)
        self.rule_name_edit.setPlaceholderText("Optional rule description")
        self.rule_enabled_chk = QCheckBox("Enabled", self)
        self.rule_enabled_chk.setChecked(True)
        self.create_rule_btn = QPushButton("Create Forwarding Email", self)
        self.create_rule_btn.setObjectName("PrimaryButton")
        self.create_rule_btn.clicked.connect(self._on_create_rule)

        form_row.addWidget(self.prefix_edit, 2)
        form_row.addWidget(self.at_domain_lbl)
        form_row.addWidget(QLabel("→", self))
        form_row.addWidget(self.dest_combo, 2)
        form_row.addWidget(self.rule_name_edit, 2)
        form_row.addWidget(self.rule_enabled_chk)
        form_row.addWidget(self.create_rule_btn)
        layout.addLayout(form_row)

        act_row = QHBoxLayout()
        self.toggle_rule_btn = QPushButton("Enable / Disable Rule", self)
        self.toggle_rule_btn.clicked.connect(self._on_toggle_rule)
        self.delete_rule_btn = QPushButton("Delete Rule", self)
        self.delete_rule_btn.setObjectName("DangerButton")
        self.delete_rule_btn.clicked.connect(self._on_delete_rule)
        act_row.addWidget(self.toggle_rule_btn)
        act_row.addWidget(self.delete_rule_btn)
        act_row.addStretch()
        layout.addLayout(act_row)

        self.rules_table = QTableWidget(0, 6, self)
        self.rules_table.setHorizontalHeaderLabels(
            ["Rule ID", "Forwarding Email", "Action", "Destination(s)", "Status", "Rule Name"]
        )
        self.rules_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.rules_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.rules_table.setAlternatingRowColors(True)
        self.rules_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.rules_table, 1)
        return w

    def _build_destinations_tab(self) -> QWidget:
        w = QWidget(self)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        row = QHBoxLayout()
        self.new_dest_edit = QLineEdit(self)
        self.new_dest_edit.setPlaceholderText("Enter destination inbox email (Cloudflare sends verification email)")
        self.add_dest_btn = QPushButton("Add Destination", self)
        self.add_dest_btn.setObjectName("PrimaryButton")
        self.add_dest_btn.clicked.connect(self._on_add_destination)
        self.del_dest_btn = QPushButton("Delete Selected", self)
        self.del_dest_btn.setObjectName("DangerButton")
        self.del_dest_btn.clicked.connect(self._on_delete_destination)
        row.addWidget(self.new_dest_edit, 1)
        row.addWidget(self.add_dest_btn)
        row.addWidget(self.del_dest_btn)
        layout.addLayout(row)

        self.dest_table = QTableWidget(0, 5, self)
        self.dest_table.setHorizontalHeaderLabels(["Address ID", "Email", "Status", "Verified At", "Created At"])
        self.dest_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.dest_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.dest_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.dest_table.setAlternatingRowColors(True)
        self.dest_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.dest_table, 1)
        return w

    def _build_dns_tab(self) -> QWidget:
        w = QWidget(self)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.zone_info_lbl = QLabel("Click 'Check Domain & Sync' to inspect zone & Email Routing DNS records.", self)
        self.zone_info_lbl.setWordWrap(True)
        layout.addWidget(self.zone_info_lbl)

        self.dns_table = QTableWidget(0, 5, self)
        self.dns_table.setHorizontalHeaderLabels(["Type", "Name", "Content", "Priority", "TTL"])
        self.dns_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.dns_table.setAlternatingRowColors(True)
        self.dns_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.dns_table, 1)
        return w

    def _build_logs_tab(self) -> QWidget:
        w = QWidget(self)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Lookback (hours):", self))
        self.hours_spin = QSpinBox(self)
        self.hours_spin.setRange(1, 168)
        self.hours_spin.setValue(24)
        self.load_logs_btn = QPushButton("Load Email Routing Logs", self)
        self.load_logs_btn.setObjectName("PrimaryButton")
        self.load_logs_btn.clicked.connect(self._on_load_logs)
        bar.addWidget(self.hours_spin)
        bar.addWidget(self.load_logs_btn)
        bar.addStretch()
        layout.addLayout(bar)

        self.logs_table = QTableWidget(0, 8, self)
        self.logs_table.setHorizontalHeaderLabels(
            ["Timestamp", "From", "To", "Status", "Action", "SPF", "DKIM", "DMARC / Error"]
        )
        self.logs_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.logs_table.setAlternatingRowColors(True)
        self.logs_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.logs_table, 1)
        return w

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.cloudflare_email"))
        self.subtitle_lbl.setText("Cloudflare Email Routing Administration • xaykenhyoutube.vn • Least-Privilege Token")

    def _on_save_token(self) -> None:
        token = self.token_edit.text().strip()
        if not token:
            self.notify("Enter a Cloudflare least-privilege API Token first.", "warning")
            return
        self.save_token_btn.setEnabled(False)
        self.state_banner.show_loading("Verifying Cloudflare API Token...")
        self.runner.submit(
            lambda: self.container.cloudflare_email.save_api_token(token),
            on_success=lambda res: (
                self.state_banner.clear_state(),
                self.token_edit.clear(),
                self.token_edit.setPlaceholderText("Token saved securely in OS Credential Vault"),
                self.notify(res.message, "success"),
            ),
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.save_token_btn.setEnabled(True),
        )

    def _on_clear_token(self) -> None:
        if not confirm_action(self, "Clear API Token", "Remove stored Cloudflare API Token from OS Credential Vault?"):
            return
        self.runner.submit(
            lambda: self.container.cloudflare_email.clear_api_token(),
            on_success=lambda _: (
                self.token_edit.setPlaceholderText("Paste least-privilege Cloudflare Scoped API Token..."),
                self.notify("Cloudflare API Token removed.", "info"),
            ),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_sync_all(self) -> None:
        domain = self.domain_edit.text().strip() or "xaykenhyoutube.vn"
        self.container.cloudflare_email.default_domain = domain
        self.container.settings_repo.set_value("cloudflare_default_domain", domain)
        self.sync_btn.setEnabled(False)
        self.state_banner.show_loading(f"Syncing Cloudflare Email Routing for {domain}...")

        async def _sync():
            overview = await self.container.cloudflare_email.get_domain_overview(domain)
            rules = await self.container.cloudflare_email.list_rules(overview.zone_id)
            destinations = await self.container.cloudflare_email.list_destinations(overview.account_id)
            return overview, rules, destinations

        self.runner.submit(
            _sync,
            on_success=self._apply_sync_data,
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.sync_btn.setEnabled(True),
        )

    def _apply_sync_data(self, payload) -> None:
        overview, rules, destinations = payload
        self._overview = overview
        self._rules = rules
        self._destinations = destinations
        self.state_banner.clear_state()

        self.zone_card.set_value(overview.zone_status.upper() or "UNKNOWN")
        self.routing_card.set_value(overview.routing_status.upper() if overview.routing_enabled else "DISABLED")
        self.rules_card.set_value(len(rules))
        self.dest_card.set_value(sum(1 for d in destinations if d.verified))
        self.dns_card.set_value(len(overview.dns_records))

        ns = ", ".join(overview.name_servers) or "-"
        self.zone_info_lbl.setText(
            f"Domain: {overview.domain} | Zone ID: {overview.zone_id} | "
            f"Account: {overview.account_name or overview.account_id} | Nameservers: {ns}"
        )

        # Populate Destination dropdown + table
        self.dest_combo.clear()
        for d in destinations:
            if d.verified:
                self.dest_combo.addItem(d.email)
        self.dest_table.setRowCount(len(destinations))
        for r, d in enumerate(destinations):
            self.dest_table.setItem(r, 0, QTableWidgetItem(d.address_id))
            self.dest_table.setItem(r, 1, QTableWidgetItem(d.email))
            self.dest_table.setCellWidget(r, 2, StatusBadge(d.status, self))
            self.dest_table.setItem(r, 3, QTableWidgetItem(d.verified_at or "-"))
            self.dest_table.setItem(r, 4, QTableWidgetItem(d.created_at or "-"))

        # Populate Rules table
        self.rules_table.setRowCount(len(rules))
        for r, rule in enumerate(rules):
            self.rules_table.setItem(r, 0, QTableWidgetItem(rule.rule_id))
            self.rules_table.setItem(r, 1, QTableWidgetItem(rule.custom_address or "(catch-all)"))
            self.rules_table.setItem(r, 2, QTableWidgetItem(rule.action_type))
            self.rules_table.setItem(r, 3, QTableWidgetItem(", ".join(rule.destinations) or "-"))
            self.rules_table.setCellWidget(r, 4, StatusBadge("ENABLED" if rule.enabled else "DISABLED", self))
            self.rules_table.setItem(r, 5, QTableWidgetItem(rule.name))

        # Populate DNS table
        self.dns_table.setRowCount(len(overview.dns_records))
        for r, rec in enumerate(overview.dns_records):
            self.dns_table.setItem(r, 0, QTableWidgetItem(rec.record_type))
            self.dns_table.setItem(r, 1, QTableWidgetItem(rec.name))
            self.dns_table.setItem(r, 2, QTableWidgetItem(rec.content))
            self.dns_table.setItem(r, 3, QTableWidgetItem(str(rec.priority) if rec.priority is not None else "-"))
            self.dns_table.setItem(r, 4, QTableWidgetItem(str(rec.ttl) if rec.ttl is not None else "-"))

        self.notify(f"Synced {overview.domain}: {len(rules)} rule(s), {len(destinations)} destination(s).", "success")

    def _on_create_rule(self) -> None:
        if self._overview is None:
            self.notify("Click 'Check Domain & Sync' first to load Zone ID.", "warning")
            return
        prefix = self.prefix_edit.text().strip()
        dest = self.dest_combo.currentText().strip()
        if not prefix or not dest:
            self.notify("Enter both an email alias and a verified destination email.", "warning")
            return
        zone_id = self._overview.zone_id
        domain = self._overview.domain
        name = self.rule_name_edit.text().strip()
        enabled = self.rule_enabled_chk.isChecked()

        self.create_rule_btn.setEnabled(False)
        self.runner.submit(
            lambda: self.container.cloudflare_email.create_forwarding_address(
                zone_id=zone_id,
                domain=domain,
                local_part=prefix,
                destination_email=dest,
                rule_name=name,
                enabled=enabled,
            ),
            on_success=lambda rule: (
                self.prefix_edit.clear(),
                self.rule_name_edit.clear(),
                self.notify(f"Created forwarding rule: {rule.custom_address}", "success"),
                self._on_sync_all(),
            ),
            on_error=lambda err: self.notify(err, "error"),
            on_done=lambda: self.create_rule_btn.setEnabled(True),
        )

    def _selected_rule(self) -> RoutingRule | None:
        row = self.rules_table.currentRow()
        if 0 <= row < len(self._rules):
            return self._rules[row]
        return None

    def _on_toggle_rule(self) -> None:
        if self._overview is None:
            return
        rule = self._selected_rule()
        if rule is None:
            self.notify("Select a routing rule first.", "warning")
            return
        zone_id = self._overview.zone_id
        self.runner.submit(
            lambda: self.container.cloudflare_email.toggle_rule(zone_id, rule, not rule.enabled),
            on_success=lambda _: (self.notify("Routing rule updated.", "success"), self._on_sync_all()),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_delete_rule(self) -> None:
        if self._overview is None:
            return
        rule = self._selected_rule()
        if rule is None:
            self.notify("Select a routing rule to delete.", "warning")
            return
        if not confirm_action(self, "Delete Routing Rule", f"Delete forwarding rule '{rule.custom_address}'?"):
            return
        zone_id = self._overview.zone_id
        self.runner.submit(
            lambda: self.container.cloudflare_email.delete_rule(zone_id, rule.rule_id, rule.custom_address),
            on_success=lambda _: (self.notify("Routing rule deleted.", "success"), self._on_sync_all()),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_add_destination(self) -> None:
        if self._overview is None:
            self.notify("Click 'Check Domain & Sync' first.", "warning")
            return
        email = self.new_dest_edit.text().strip()
        if not email:
            self.notify("Enter a destination email address.", "warning")
            return
        acct_id = self._overview.account_id
        self.runner.submit(
            lambda: self.container.cloudflare_email.add_destination(acct_id, email),
            on_success=lambda d: (
                self.new_dest_edit.clear(),
                self.notify(f"Added {d.email} ({d.status}). Check inbox for Cloudflare verification link.", "success"),
                self._on_sync_all(),
            ),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_delete_destination(self) -> None:
        if self._overview is None:
            return
        row = self.dest_table.currentRow()
        if not (0 <= row < len(self._destinations)):
            self.notify("Select a destination address first.", "warning")
            return
        dest = self._destinations[row]
        if not confirm_action(self, "Delete Destination", f"Delete destination address '{dest.email}'?"):
            return
        acct_id = self._overview.account_id
        self.runner.submit(
            lambda: self.container.cloudflare_email.delete_destination(acct_id, dest.address_id, dest.email),
            on_success=lambda _: (self.notify("Destination deleted.", "success"), self._on_sync_all()),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_load_logs(self) -> None:
        if self._overview is None:
            self.notify("Click 'Check Domain & Sync' first.", "warning")
            return
        zone_id = self._overview.zone_id
        hours = self.hours_spin.value()
        self.load_logs_btn.setEnabled(False)
        self.state_banner.show_loading("Loading Cloudflare Email Routing activity logs...")
        self.runner.submit(
            lambda: self.container.cloudflare_email.get_logs(zone_id, hours=hours),
            on_success=self._apply_logs,
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.load_logs_btn.setEnabled(True),
        )

    def _apply_logs(self, logs: list[EmailRoutingLogEntry]) -> None:
        self._logs = logs
        self.state_banner.clear_state()
        self.logs_table.setRowCount(len(logs))
        for r, lg in enumerate(logs):
            self.logs_table.setItem(r, 0, QTableWidgetItem(lg.timestamp))
            self.logs_table.setItem(r, 1, QTableWidgetItem(lg.from_address))
            self.logs_table.setItem(r, 2, QTableWidgetItem(lg.to_address))
            self.logs_table.setCellWidget(r, 3, StatusBadge(lg.status or "UNKNOWN", self))
            self.logs_table.setItem(r, 4, QTableWidgetItem(lg.action or "-"))
            self.logs_table.setItem(r, 5, QTableWidgetItem(lg.spf or "-"))
            self.logs_table.setItem(r, 6, QTableWidgetItem(lg.dkim or "-"))
            dmarc_err = " | ".join(x for x in (lg.dmarc, lg.error_detail) if x)
            self.logs_table.setItem(r, 7, QTableWidgetItem(dmarc_err or "-"))
        self.notify(f"Loaded {len(logs)} email routing log entry(s).", "info")

    def _on_export_excel(self) -> None:
        if not self._rules and not self._destinations:
            self.notify("Sync Cloudflare data before exporting to Excel.", "warning")
            return
        folder = QFileDialog.getExistingDirectory(
            self, "Select Output Folder", str(self.container.settings.default_export_dir)
        )
        if not folder:
            return
        domain = self._overview.domain if self._overview else (self.domain_edit.text().strip() or "xaykenhyoutube.vn")
        self.runner.submit(
            lambda: self.container.cloudflare_email.export_to_excel(
                domain=domain,
                rules=self._rules,
                destinations=self._destinations,
                output_dir=Path(folder),
            ),
            on_success=lambda p: self.notify(f"Exported Cloudflare emails to {p.name}", "success"),
            on_error=lambda err: self.notify(err, "error"),
        )
