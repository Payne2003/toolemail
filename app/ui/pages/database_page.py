"""06. Email Database page (search, multi-filter, sort, pagination, details, copy, delete, dedup, retention)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from app.auth.models import SensitiveAction
from app.config.i18n import tr
from app.models.email_record import VerificationStatus
from app.repositories.email_repo import EmailFilter
from app.ui.dialogs.confirm_dialog import EmailDetailDialog, confirm_action
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.status_badge import StatusBadge


class DatabasePage(BasePage):
    """Full-featured paginated B2B Email Database manager."""

    export_selected_requested = Signal(list)

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)
        self._page = 1
        self._page_size = 50
        self._total_pages = 1

        self.dedup_btn = QPushButton(tr("btn.dedup"), self)
        self.dedup_btn.clicked.connect(self._on_dedup)
        self.purge_btn = QPushButton(tr("btn.purge_retention"), self)
        self.purge_btn.clicked.connect(self._on_purge)
        self.refresh_btn = QPushButton(tr("btn.refresh"), self)
        self.refresh_btn.clicked.connect(self.refresh_data)
        self.header_row.addWidget(self.dedup_btn)
        self.header_row.addWidget(self.purge_btn)
        self.header_row.addWidget(self.refresh_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        # Filter bar
        flt_row = QHBoxLayout()
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Search email, domain, company, city, industry...")
        self.search_edit.returnPressed.connect(self._reset_and_refresh)

        self.country_combo = QComboBox(self)
        self.country_combo.addItem("All Countries", "")
        self.country_combo.currentIndexChanged.connect(lambda _: self._reset_and_refresh())

        self.status_combo = QComboBox(self)
        self.status_combo.addItem("All Statuses", "")
        for st in VerificationStatus:
            self.status_combo.addItem(st.value, st.value)
        self.status_combo.currentIndexChanged.connect(lambda _: self._reset_and_refresh())

        self.sort_combo = QComboBox(self)
        self.sort_combo.addItem("Newest First", ("collection_date", True))
        self.sort_combo.addItem("Oldest First", ("collection_date", False))
        self.sort_combo.addItem("Email A-Z", ("email", False))
        self.sort_combo.addItem("Domain A-Z", ("domain", False))
        self.sort_combo.addItem("Country A-Z", ("country", False))
        self.sort_combo.currentIndexChanged.connect(lambda _: self._reset_and_refresh())

        search_btn = QPushButton("Filter", self)
        search_btn.setObjectName("PrimaryButton")
        search_btn.clicked.connect(self._reset_and_refresh)

        flt_row.addWidget(self.search_edit, 3)
        flt_row.addWidget(self.country_combo, 1)
        flt_row.addWidget(self.status_combo, 1)
        flt_row.addWidget(self.sort_combo, 1)
        flt_row.addWidget(search_btn)
        self.root_layout.addLayout(flt_row)

        # Action toolbar
        act_row = QHBoxLayout()
        self.details_btn = QPushButton(tr("btn.details"), self)
        self.details_btn.clicked.connect(self._on_view_details)
        self.copy_btn = QPushButton(tr("btn.copy"), self)
        self.copy_btn.clicked.connect(self._on_copy_selected)
        self.export_sel_btn = QPushButton("Export Selected", self)
        self.export_sel_btn.clicked.connect(self._on_export_selected)
        self.delete_btn = QPushButton(tr("btn.delete"), self)
        self.delete_btn.setObjectName("DangerButton")
        self.delete_btn.clicked.connect(self._on_delete_selected)

        act_row.addWidget(self.details_btn)
        act_row.addWidget(self.copy_btn)
        act_row.addWidget(self.export_sel_btn)
        act_row.addWidget(self.delete_btn)
        act_row.addStretch()
        self.count_lbl = QLabel("0 records", self)
        act_row.addWidget(self.count_lbl)
        self.root_layout.addLayout(act_row)

        self.table = QTableWidget(0, 10, self)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Email", "Domain", "Company", "Country", "State/City", "Industry", "Status", "Collected", "Job"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._on_view_details)
        self.root_layout.addWidget(self.table, 1)

        # Pagination bar
        pg_row = QHBoxLayout()
        pg_row.addStretch()
        self.prev_btn = QPushButton("← Prev", self)
        self.prev_btn.clicked.connect(self._prev_page)
        self.page_lbl = QLabel("Page 1 / 1", self)
        self.next_btn = QPushButton("Next →", self)
        self.next_btn.clicked.connect(self._next_page)
        pg_row.addWidget(self.prev_btn)
        pg_row.addWidget(self.page_lbl)
        pg_row.addWidget(self.next_btn)
        pg_row.addStretch()
        self.root_layout.addLayout(pg_row)

        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.database"))
        self.subtitle_lbl.setText("Indexed SQLite B2B contact repository with deduplication & retention control")

    def _reset_and_refresh(self) -> None:
        self._page = 1
        self.refresh_data()

    def _prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self.refresh_data()

    def _next_page(self) -> None:
        if self._page < self._total_pages:
            self._page += 1
            self.refresh_data()

    def _selected_ids(self) -> list[int]:
        ids: list[int] = []
        for idx in self.table.selectionModel().selectedRows():
            item = self.table.item(idx.row(), 0)
            if item:
                ids.append(int(item.text()))
        return ids

    def _on_view_details(self) -> None:
        ids = self._selected_ids()
        if not ids:
            self.notify("Select an email record first.", "warning")
            return
        rec = self.container.email_repo.get_by_id(ids[0])
        if rec:
            EmailDetailDialog(rec, parent=self).exec()

    def _on_copy_selected(self) -> None:
        rows = [idx.row() for idx in self.table.selectionModel().selectedRows()]
        if not rows:
            self.notify("Select one or more rows to copy.", "warning")
            return
        emails = [self.table.item(r, 1).text() for r in rows if self.table.item(r, 1)]
        cb = QApplication.clipboard()
        if cb:
            cb.setText("\n".join(emails))
        self.notify(f"Copied {len(emails)} email(s) to clipboard.", "success")

    def _on_export_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            self.notify("Select one or more rows to export.", "warning")
            return
        self.export_selected_requested.emit(ids)

    def _on_delete_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            self.notify("Select records to delete.", "warning")
            return
        if not confirm_action(self, "Confirm Deletion", f"Permanently delete {len(ids)} selected email record(s)?"):
            return

        async def _delete():
            await self.container.auth_manager.require_server_authorization(
                SensitiveAction.EMAIL_DELETE, {"count": len(ids)}
            )
            deleted = self.container.email_repo.delete_by_ids(ids)
            self.container.audit_service.log("email.delete", details=f"Deleted {deleted} records")
            return deleted

        self.runner.submit(
            _delete,
            on_success=lambda n: (self.refresh_data(), self.notify(f"Deleted {n} record(s).", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _on_dedup(self) -> None:
        removed = self.container.email_repo.deduplicate()
        self.container.audit_service.log("email.deduplicate", details=f"Removed {removed} duplicates")
        self.refresh_data()
        self.notify(f"Deduplication complete: removed {removed} duplicate(s).", "info")

    def _on_purge(self) -> None:
        days = self.container.settings.data_retention_days
        if not confirm_action(
            self,
            "Data Retention Cleanup",
            f"Delete email records collected more than {days} days ago?",
        ):
            return

        async def _purge():
            await self.container.auth_manager.require_server_authorization(
                SensitiveAction.EMAIL_DELETE, {"retention_days": days}
            )
            removed = self.container.email_repo.purge_older_than(days)
            self.container.audit_service.log(
                "email.retention_purge", details=f"Purged {removed} records older than {days} days"
            )
            return removed

        self.runner.submit(
            _purge,
            on_success=lambda n: (self.refresh_data(), self.notify(f"Purged {n} expired record(s).", "success")),
            on_error=lambda err: self.notify(err, "error"),
        )

    def _sync_country_filter(self) -> None:
        current = str(self.country_combo.currentData() or "")
        countries = self.container.email_repo.distinct_values("country")
        self.country_combo.blockSignals(True)
        self.country_combo.clear()
        self.country_combo.addItem("All Countries", "")
        for c in countries:
            self.country_combo.addItem(c, c)
        idx = self.country_combo.findData(current)
        if idx >= 0:
            self.country_combo.setCurrentIndex(idx)
        self.country_combo.blockSignals(False)

    def refresh_data(self) -> None:
        self._sync_country_filter()
        sort_by, sort_desc = self.sort_combo.currentData() or ("collection_date", True)
        flt = EmailFilter(
            search=self.search_edit.text().strip(),
            country=str(self.country_combo.currentData() or ""),
            verification_status=str(self.status_combo.currentData() or ""),
            sort_by=sort_by,
            sort_desc=sort_desc,
            page=self._page,
            page_size=self._page_size,
        )
        paged = self.container.email_repo.list_paged(flt)
        self._total_pages = paged.total_pages
        self.count_lbl.setText(f"{paged.total:,} records")
        self.page_lbl.setText(f"Page {paged.page} / {paged.total_pages}")
        self.prev_btn.setEnabled(paged.page > 1)
        self.next_btn.setEnabled(paged.page < paged.total_pages)

        self.table.setRowCount(len(paged.items))
        if not paged.items:
            self.state_banner.show_empty(tr("state.empty"))
        else:
            self.state_banner.clear_state()

        for r, item in enumerate(paged.items):
            self.table.setItem(r, 0, QTableWidgetItem(str(item.id)))
            self.table.setItem(r, 1, QTableWidgetItem(item.email))
            self.table.setItem(r, 2, QTableWidgetItem(item.domain))
            self.table.setItem(r, 3, QTableWidgetItem(item.company or "-"))
            self.table.setItem(r, 4, QTableWidgetItem(item.country or "-"))
            loc = ", ".join(x for x in (item.state, item.city) if x)
            self.table.setItem(r, 5, QTableWidgetItem(loc or "-"))
            self.table.setItem(r, 6, QTableWidgetItem(item.industry or "-"))
            self.table.setCellWidget(r, 7, StatusBadge(item.verification_status, self))
            self.table.setItem(
                r, 8, QTableWidgetItem(item.collection_date.strftime("%Y-%m-%d %H:%M") if item.collection_date else "")
            )
            self.table.setItem(r, 9, QTableWidgetItem(str(item.job_id) if item.job_id is not None else "-"))
