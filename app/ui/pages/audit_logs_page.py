"""10. System Audit Logs page."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from app.config.i18n import tr
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.status_badge import StatusBadge


class AuditLogsPage(BasePage):
    """Searchable security and operational audit trail."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.refresh_btn = QPushButton(tr("btn.refresh"), self)
        self.refresh_btn.clicked.connect(self.refresh_data)
        self.header_row.addWidget(self.refresh_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        bar = QHBoxLayout()
        self.search_edit = QLineEdit(self)
        self.search_edit.setPlaceholderText("Search action, actor, resource, or detail...")
        self.search_edit.returnPressed.connect(self.refresh_data)
        search_btn = QPushButton("Search", self)
        search_btn.setObjectName("PrimaryButton")
        search_btn.clicked.connect(self.refresh_data)
        bar.addWidget(self.search_edit, 1)
        bar.addWidget(search_btn)
        self.root_layout.addLayout(bar)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(["Time", "Actor", "Role", "Action", "Resource", "Status", "Details"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.root_layout.addWidget(self.table, 1)

        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.audit_logs"))
        self.subtitle_lbl.setText("Redacted, tamper-evident operational & security trail")

    def refresh_data(self) -> None:
        logs = self.container.audit_service.list_logs(search=self.search_edit.text().strip())
        self.table.setRowCount(len(logs))
        if not logs:
            self.state_banner.show_empty("No audit log entries found.")
        else:
            self.state_banner.clear_state()

        for r, item in enumerate(logs):
            self.table.setItem(
                r, 0, QTableWidgetItem(item.created_at.strftime("%Y-%m-%d %H:%M:%S") if item.created_at else "")
            )
            self.table.setItem(r, 1, QTableWidgetItem(item.actor_email or item.actor_id))
            self.table.setItem(r, 2, QTableWidgetItem(item.actor_role or "-"))
            self.table.setItem(r, 3, QTableWidgetItem(item.action))
            self.table.setItem(r, 4, QTableWidgetItem(item.resource or "-"))
            self.table.setCellWidget(r, 5, StatusBadge(item.status, self))
            self.table.setItem(r, 6, QTableWidgetItem(item.details or "-"))
