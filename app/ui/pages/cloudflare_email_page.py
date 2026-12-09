"""11. Cloudflare Email Manager page for xaykenhyoutube.vn with Bulk Generator (Catch-all & Cloudflare API modes)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.config.i18n import tr
from app.models.cloudflare_email import BulkGenerationMode, NamingStyle
from app.modules.cloudflare_email.models import (
    BulkGenerateRequest,
    BulkGenerateResult,
    CatchAllRule,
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
    """Cloudflare Email Routing & Bulk Generator console for xaykenhyoutube.vn.

    Supports both Catch-all (no 200-rule limit) and Cloudflare API (per-rule management, max 200/domain).
    Strictly manages Cloudflare Email Routing only — never creates Google or YouTube accounts automatically.
    """

    bulk_progress_signal = Signal(int, int)

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)
        self._overview: CloudflareDomainOverview | None = None
        self._catch_all: CatchAllRule | None = None
        self._rules: list[RoutingRule] = []
        self._destinations: list[DestinationAddress] = []
        self._logs: list[EmailRoutingLogEntry] = []

        self.bulk_progress_signal.connect(self._on_bulk_progress)

        self.sync_btn = QPushButton("Check Domain & Sync", self)
        self.sync_btn.setObjectName("PrimaryButton")
        self.sync_btn.clicked.connect(self._on_sync_all)

        self.export_btn = QPushButton("Xuất Excel (.xlsx)", self)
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
        self.domain_edit.textChanged.connect(self._update_bulk_preview)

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

        cg.addWidget(QLabel("Tên miền:", self), 0, 0)
        cg.addWidget(self.domain_edit, 0, 1)
        cg.addWidget(QLabel("Cloudflare API Token:", self), 0, 2)
        cg.addWidget(self.token_edit, 0, 3)
        cg.addWidget(self.save_token_btn, 0, 4)
        cg.addWidget(self.clear_token_btn, 0, 5)
        self.root_layout.addWidget(conn_card)

        # KPI Status Strip
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.zone_card = StatCard("Zone Status", "—", "#38BDF8", self)
        self.routing_card = StatCard("Email Routing", "—", "#10B981", self)
        self.catch_all_card = StatCard("Catch-all", "—", "#2DD4BF", self)
        self.generated_card = StatCard("Email đã tạo", "0", "#8B5CF6", self)
        self.rules_card = StatCard("Rules (Max 200)", "0/200", "#6366F1", self)
        self.dest_card = StatCard("Email đích OK", "0", "#22C55E", self)
        for c in (
            self.zone_card,
            self.routing_card,
            self.catch_all_card,
            self.generated_card,
            self.rules_card,
            self.dest_card,
        ):
            kpi_row.addWidget(c)
        self.root_layout.addLayout(kpi_row)

        # 5 Tabs: Bulk Generator | Forwarding Rules | Destinations | Domain & DNS | Logs
        self.tabs = QTabWidget(self)
        self.tabs.addTab(self._build_bulk_tab(), "Tạo hàng loạt (Bulk)")
        self.tabs.addTab(self._build_rules_tab(), "Quy tắc định tuyến (Rules)")
        self.tabs.addTab(self._build_destinations_tab(), "Địa chỉ nhận thư")
        self.tabs.addTab(self._build_dns_tab(), "Trạng thái & DNS")
        self.tabs.addTab(self._build_logs_tab(), "Nhật ký nhận thư")
        self.root_layout.addWidget(self.tabs, 1)

        self.retranslate()
        self._update_bulk_preview()
        self.refresh_data()

    def _build_bulk_tab(self) -> QWidget:
        w = QWidget(self)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        form_card = QFrame(w)
        form_card.setObjectName("Card")
        grid = QGridLayout(form_card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setSpacing(10)

        self.bulk_prefix_edit = QLineEdit("project", w)
        self.bulk_prefix_edit.setPlaceholderText("project")
        self.bulk_prefix_edit.textChanged.connect(self._update_bulk_preview)

        self.bulk_count_spin = QSpinBox(w)
        self.bulk_count_spin.setRange(1, 5000)
        self.bulk_count_spin.setValue(100)
        self.bulk_count_spin.valueChanged.connect(self._update_bulk_preview)

        self.bulk_start_spin = QSpinBox(w)
        self.bulk_start_spin.setRange(1, 999999)
        self.bulk_start_spin.setValue(1)
        self.bulk_start_spin.valueChanged.connect(self._update_bulk_preview)

        self.bulk_naming_combo = QComboBox(w)
        self.bulk_naming_combo.addItem("Số thứ tự (project001, project002...)", NamingStyle.SEQUENTIAL.value)
        self.bulk_naming_combo.addItem("Tên ngẫu nhiên (project_xxxxxxx)", NamingStyle.RANDOM.value)
        self.bulk_naming_combo.currentIndexChanged.connect(self._update_bulk_preview)

        self.bulk_mode_combo = QComboBox(w)
        self.bulk_mode_combo.addItem(
            "Catch-all — Không giới hạn 200 quy tắc (Khuyên dùng)", BulkGenerationMode.CATCH_ALL.value
        )
        self.bulk_mode_combo.addItem(
            "Cloudflare API — Tạo quy tắc riêng (Tối đa 200/tên miền)", BulkGenerationMode.CLOUDFLARE_API.value
        )
        self.bulk_mode_combo.currentIndexChanged.connect(self._on_bulk_mode_changed)

        self.bulk_dest_combo = QComboBox(w)
        self.bulk_dest_combo.setEditable(True)
        self.bulk_dest_combo.setPlaceholderText("Hộp thư đích đã xác minh (vd: inbox@hanamedia.vn)")

        self.auto_catch_all_chk = QCheckBox("Tự động bật & cấu hình Catch-all về Email đích trên Cloudflare", w)
        self.auto_catch_all_chk.setChecked(True)

        self.bulk_generate_btn = QPushButton("Tạo hàng loạt", w)
        self.bulk_generate_btn.setObjectName("PrimaryButton")
        self.bulk_generate_btn.clicked.connect(self._on_bulk_generate)

        grid.addWidget(QLabel("Tiền tố:", w), 0, 0)
        grid.addWidget(self.bulk_prefix_edit, 0, 1)
        grid.addWidget(QLabel("Số lượng:", w), 0, 2)
        grid.addWidget(self.bulk_count_spin, 0, 3)
        grid.addWidget(QLabel("Số bắt đầu:", w), 0, 4)
        grid.addWidget(self.bulk_start_spin, 0, 5)

        grid.addWidget(QLabel("Kiểu tên:", w), 1, 0)
        grid.addWidget(self.bulk_naming_combo, 1, 1, 1, 2)
        grid.addWidget(QLabel("Chế độ:", w), 1, 3)
        grid.addWidget(self.bulk_mode_combo, 1, 4, 1, 2)

        grid.addWidget(QLabel("Email đích:", w), 2, 0)
        grid.addWidget(self.bulk_dest_combo, 2, 1, 1, 2)
        grid.addWidget(self.auto_catch_all_chk, 2, 3, 1, 2)
        grid.addWidget(self.bulk_generate_btn, 2, 5)

        self.bulk_preview_lbl = QLabel("", w)
        self.bulk_preview_lbl.setObjectName("MutedNote")
        self.bulk_preview_lbl.setWordWrap(True)
        grid.addWidget(self.bulk_preview_lbl, 3, 0, 1, 6)

        self.bulk_progress = QProgressBar(w)
        self.bulk_progress.setValue(0)
        grid.addWidget(self.bulk_progress, 4, 0, 1, 6)
        layout.addWidget(form_card)

        # Generated list toolbar
        bar = QHBoxLayout()
        self.bulk_search_edit = QLineEdit(w)
        self.bulk_search_edit.setPlaceholderText("Tìm email đã tạo, tiền tố hoặc email đích...")
        self.bulk_search_edit.returnPressed.connect(self._refresh_generated_table)

        self.bulk_mode_filter = QComboBox(w)
        self.bulk_mode_filter.addItem("Tất cả chế độ", "")
        self.bulk_mode_filter.addItem("Catch-all", BulkGenerationMode.CATCH_ALL.value)
        self.bulk_mode_filter.addItem("Cloudflare API", BulkGenerationMode.CLOUDFLARE_API.value)
        self.bulk_mode_filter.currentIndexChanged.connect(lambda _: self._refresh_generated_table())

        search_btn = QPushButton("Lọc", w)
        search_btn.clicked.connect(self._refresh_generated_table)

        self.bulk_copy_btn = QPushButton("Sao chép đã chọn", w)
        self.bulk_copy_btn.clicked.connect(self._on_copy_generated)

        self.bulk_delete_btn = QPushButton("Xóa đã chọn", w)
        self.bulk_delete_btn.setObjectName("DangerButton")
        self.bulk_delete_btn.clicked.connect(self._on_delete_generated)

        bar.addWidget(self.bulk_search_edit, 2)
        bar.addWidget(self.bulk_mode_filter, 1)
        bar.addWidget(search_btn)
        bar.addWidget(self.bulk_copy_btn)
        bar.addWidget(self.bulk_delete_btn)
        layout.addLayout(bar)

        self.generated_table = QTableWidget(0, 8, w)
        self.generated_table.setHorizontalHeaderLabels(
            ["ID", "Email đã tạo", "Chế độ", "Kiểu tên", "Email đích", "Rule ID", "Trạng thái", "Thời gian tạo"]
        )
        self.generated_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.generated_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.generated_table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.generated_table.setAlternatingRowColors(True)
        self.generated_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.generated_table, 1)
        return w

    def _build_rules_tab(self) -> QWidget:
        w = QWidget(self)
        layout = QVBoxLayout(w)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        form_row = QHBoxLayout()
        self.prefix_edit = QLineEdit(self)
        self.prefix_edit.setPlaceholderText("alias (vd: contact, admin, support)")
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

        self.zone_info_lbl = QLabel("Bấm 'Check Domain & Sync' để kiểm tra Zone, Catch-all và bản ghi DNS.", self)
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
        self.subtitle_lbl.setText(
            "Cloudflare Email Routing & Bulk Generator (Catch-all / API) • xaykenhyoutube.vn • Không tạo tài khoản Google/YouTube"
        )

    def refresh_data(self) -> None:
        self._refresh_generated_table()

    def _on_bulk_mode_changed(self) -> None:
        is_catch_all = str(self.bulk_mode_combo.currentData()) == BulkGenerationMode.CATCH_ALL.value
        self.auto_catch_all_chk.setVisible(is_catch_all)
        self.bulk_count_spin.setMaximum(5000 if is_catch_all else 200)
        self._update_bulk_preview()

    def _update_bulk_preview(self) -> None:
        domain = self.domain_edit.text().strip().lower() or "xaykenhyoutube.vn"
        prefix = self.bulk_prefix_edit.text().strip().lower() or "project"
        count = self.bulk_count_spin.value()
        start = self.bulk_start_spin.value()
        style = str(self.bulk_naming_combo.currentData())
        mode = str(self.bulk_mode_combo.currentData())

        if style == NamingStyle.SEQUENTIAL.value:
            pad = max(3, len(str(start + count - 1)))
            first = f"{prefix}{start:0{pad}d}@{domain}"
            second = f"{prefix}{start + 1:0{pad}d}@{domain}"
            last = f"{prefix}{start + count - 1:0{pad}d}@{domain}"
            sample = f"{first}, {second}, ... , {last}" if count > 2 else f"{first}"
        else:
            sample = f"{prefix}_a7k2m9@{domain}, {prefix}_x4p8q1@{domain}, ... ({count} địa chỉ ngẫu nhiên)"

        mode_hint = (
            "Catch-all: Không cần tạo từng quy tắc, không vướng giới hạn 200 quy tắc/tên miền."
            if mode == BulkGenerationMode.CATCH_ALL.value
            else "Cloudflare API: Tạo từng quy tắc định tuyến riêng trên Cloudflare (tối đa 200 quy tắc/tên miền)."
        )
        self.bulk_preview_lbl.setText(f"Xem trước: {sample}  |  {mode_hint}")

    def _on_bulk_progress(self, current: int, total: int) -> None:
        pct = 100 if total <= 0 else min(100, int((current / total) * 100))
        self.bulk_progress.setValue(pct)
        self.bulk_progress.setFormat(f"{current}/{total} ({pct}%)")

    def _on_bulk_generate(self) -> None:
        domain = self.domain_edit.text().strip().lower() or "xaykenhyoutube.vn"
        prefix = self.bulk_prefix_edit.text().strip().lower()
        dest = self.bulk_dest_combo.currentText().strip()
        mode = str(self.bulk_mode_combo.currentData())
        naming = str(self.bulk_naming_combo.currentData())
        count = self.bulk_count_spin.value()
        start = self.bulk_start_spin.value()

        if not prefix:
            self.notify("Vui lòng nhập tiền tố (vd: project).", "warning")
            return
        if not dest:
            self.notify("Vui lòng chọn hoặc nhập Email đích đã xác minh.", "warning")
            return

        req = BulkGenerateRequest(
            domain=domain,
            prefix=prefix,
            count=count,
            start_index=start,
            naming_style=naming,
            mode=mode,
            destination_email=dest,
            zone_id=self._overview.zone_id if self._overview and self._overview.domain == domain else "",
            auto_enable_catch_all=self.auto_catch_all_chk.isChecked(),
        )

        self.bulk_generate_btn.setEnabled(False)
        self.bulk_progress.setValue(0)
        self.state_banner.show_loading(f"Đang tạo hàng loạt {count} email cho {domain} ({mode})...")

        self.runner.submit(
            lambda: self.container.cloudflare_email.bulk_generate_emails(
                req,
                progress_cb=lambda c, t: self.bulk_progress_signal.emit(c, t),
            ),
            on_success=self._on_bulk_finished,
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.bulk_generate_btn.setEnabled(True),
        )

    def _on_bulk_finished(self, res: BulkGenerateResult) -> None:
        self.state_banner.clear_state()
        self.bulk_progress.setValue(100)
        self._refresh_generated_table()
        if res.catch_all_configured:
            self.catch_all_card.set_value("ENABLED")
        summary = (
            f"Đã tạo {res.created_count}/{res.requested_count} email ({res.mode})"
            + (f", bỏ qua {res.skipped_duplicates} trùng lặp" if res.skipped_duplicates else "")
            + (f", lỗi {res.failed_count}" if res.failed_count else "")
        )
        level = "success" if res.failed_count == 0 else "warning"
        self.notify(summary, level)
        if res.mode == BulkGenerationMode.CLOUDFLARE_API.value and self._overview:
            self._on_sync_all()

    def _refresh_generated_table(self) -> None:
        domain = self.domain_edit.text().strip().lower()
        mode = str(self.bulk_mode_filter.currentData() or "")
        search = self.bulk_search_edit.text().strip()
        records = self.container.cloudflare_email.list_generated_emails(
            domain=domain, mode=mode, search=search
        )
        self.generated_card.set_value(len(records))
        self.generated_table.setRowCount(len(records))
        for r, item in enumerate(records):
            self.generated_table.setItem(r, 0, QTableWidgetItem(str(item.id)))
            self.generated_table.setItem(r, 1, QTableWidgetItem(item.email))
            self.generated_table.setCellWidget(r, 2, StatusBadge(item.mode, self))
            self.generated_table.setItem(r, 3, QTableWidgetItem(item.naming_style))
            self.generated_table.setItem(r, 4, QTableWidgetItem(item.destination_email))
            self.generated_table.setItem(r, 5, QTableWidgetItem(item.cloudflare_rule_id or "-"))
            self.generated_table.setCellWidget(r, 6, StatusBadge(item.status, self))
            self.generated_table.setItem(
                r, 7, QTableWidgetItem(item.created_at.strftime("%Y-%m-%d %H:%M") if item.created_at else "")
            )

    def _on_copy_generated(self) -> None:
        rows = [idx.row() for idx in self.generated_table.selectionModel().selectedRows()]
        if not rows:
            rows = list(range(self.generated_table.rowCount()))
        emails = [self.generated_table.item(r, 1).text() for r in rows if self.generated_table.item(r, 1)]
        if not emails:
            self.notify("Chưa có email nào để sao chép.", "warning")
            return
        cb = QApplication.clipboard()
        if cb:
            cb.setText("\n".join(emails))
        self.notify(f"Đã sao chép {len(emails)} địa chỉ email.", "success")

    def _on_delete_generated(self) -> None:
        ids = []
        for idx in self.generated_table.selectionModel().selectedRows():
            item = self.generated_table.item(idx.row(), 0)
            if item:
                ids.append(int(item.text()))
        if not ids:
            self.notify("Chọn ít nhất một dòng để xóa khỏi danh sách đã lưu.", "warning")
            return
        if not confirm_action(self, "Xác nhận xóa", f"Xóa {len(ids)} email đã tạo khỏi cơ sở dữ liệu local?"):
            return
        self.runner.submit(
            lambda: self.container.cloudflare_email.delete_generated_emails(ids),
            on_success=lambda n: (self._refresh_generated_table(), self.notify(f"Đã xóa {n} bản ghi.", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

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
            catch_all = await self.container.cloudflare_email.get_catch_all_status(overview.zone_id)
            return overview, rules, destinations, catch_all

        self.runner.submit(
            _sync,
            on_success=self._apply_sync_data,
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.sync_btn.setEnabled(True),
        )

    def _apply_sync_data(self, payload) -> None:
        overview, rules, destinations, catch_all = payload
        self._overview = overview
        self._rules = rules
        self._destinations = destinations
        self._catch_all = catch_all
        self.state_banner.clear_state()

        self.zone_card.set_value(overview.zone_status.upper() or "UNKNOWN")
        self.routing_card.set_value(overview.routing_status.upper() if overview.routing_enabled else "DISABLED")
        self.catch_all_card.set_value("ENABLED" if catch_all.enabled else "DISABLED")
        self.rules_card.set_value(f"{len(rules)}/200")
        self.dest_card.set_value(sum(1 for d in destinations if d.verified))

        ns = ", ".join(overview.name_servers) or "-"
        ca_dest = ", ".join(catch_all.destinations) if catch_all.destinations else catch_all.action_type
        self.zone_info_lbl.setText(
            f"Domain: {overview.domain} | Zone ID: {overview.zone_id} | "
            f"Catch-all: {'ENABLED' if catch_all.enabled else 'DISABLED'} ({ca_dest}) | Nameservers: {ns}"
        )

        # Populate both Destination dropdowns (Bulk tab + Single Rule tab)
        verified_dests = [d.email for d in destinations if d.verified]
        for combo in (self.dest_combo, self.bulk_dest_combo):
            prev = combo.currentText().strip()
            combo.clear()
            for email in verified_dests:
                combo.addItem(email)
            if prev and prev not in verified_dests:
                combo.setEditText(prev)
            elif catch_all.destinations and not prev:
                combo.setEditText(catch_all.destinations[0])

        self.dest_table.setRowCount(len(destinations))
        for r, d in enumerate(destinations):
            self.dest_table.setItem(r, 0, QTableWidgetItem(d.address_id))
            self.dest_table.setItem(r, 1, QTableWidgetItem(d.email))
            self.dest_table.setCellWidget(r, 2, StatusBadge(d.status, self))
            self.dest_table.setItem(r, 3, QTableWidgetItem(d.verified_at or "-"))
            self.dest_table.setItem(r, 4, QTableWidgetItem(d.created_at or "-"))

        self.rules_table.setRowCount(len(rules))
        for r, rule in enumerate(rules):
            self.rules_table.setItem(r, 0, QTableWidgetItem(rule.rule_id))
            self.rules_table.setItem(r, 1, QTableWidgetItem(rule.custom_address or "(catch-all)"))
            self.rules_table.setItem(r, 2, QTableWidgetItem(rule.action_type))
            self.rules_table.setItem(r, 3, QTableWidgetItem(", ".join(rule.destinations) or "-"))
            self.rules_table.setCellWidget(r, 4, StatusBadge("ENABLED" if rule.enabled else "DISABLED", self))
            self.rules_table.setItem(r, 5, QTableWidgetItem(rule.name))

        self.dns_table.setRowCount(len(overview.dns_records))
        for r, rec in enumerate(overview.dns_records):
            self.dns_table.setItem(r, 0, QTableWidgetItem(rec.record_type))
            self.dns_table.setItem(r, 1, QTableWidgetItem(rec.name))
            self.dns_table.setItem(r, 2, QTableWidgetItem(rec.content))
            self.dns_table.setItem(r, 3, QTableWidgetItem(str(rec.priority) if rec.priority is not None else "-"))
            self.dns_table.setItem(r, 4, QTableWidgetItem(str(rec.ttl) if rec.ttl is not None else "-"))

        self._refresh_generated_table()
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
        domain = self._overview.domain if self._overview else (self.domain_edit.text().strip() or "xaykenhyoutube.vn")
        gen_rows = self.container.cloudflare_email.list_generated_emails(domain=domain)
        if not gen_rows and not self._rules and not self._destinations:
            self.notify("Chưa có dữ liệu email để xuất Excel.", "warning")
            return
        folder = QFileDialog.getExistingDirectory(
            self, "Chọn thư mục lưu file Excel", str(self.container.settings.default_export_dir)
        )
        if not folder:
            return
        self.runner.submit(
            lambda: self.container.cloudflare_email.export_to_excel(
                domain=domain,
                rules=self._rules,
                destinations=self._destinations,
                generated_records=gen_rows,
                output_dir=Path(folder),
            ),
            on_success=lambda p: self.notify(f"Đã xuất Excel -> {p.name}", "success"),
            on_error=lambda err: self.notify(err, "error"),
        )
