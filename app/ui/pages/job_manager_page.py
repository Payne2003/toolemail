"""07. Job Manager page (Start/Resume, Pause, Cancel, Stop, Retry, progress tracking, error log)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from app.config.i18n import tr
from app.models.job import JobStatus
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.status_badge import StatusBadge


class JobManagerPage(BasePage):
    """Background task controller & job history inspector."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.refresh_btn = QPushButton(tr("btn.refresh"), self)
        self.refresh_btn.clicked.connect(self.refresh_data)
        self.header_row.addWidget(self.refresh_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        bar = QHBoxLayout()
        self.resume_btn = QPushButton(tr("btn.resume") + " / " + tr("btn.retry"), self)
        self.resume_btn.setObjectName("PrimaryButton")
        self.resume_btn.clicked.connect(self._on_resume_or_retry)
        self.pause_btn = QPushButton(tr("btn.pause"), self)
        self.pause_btn.clicked.connect(self._on_pause)
        self.stop_btn = QPushButton(tr("btn.stop"), self)
        self.stop_btn.clicked.connect(self._on_stop)
        self.cancel_btn = QPushButton(tr("btn.cancel"), self)
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.clicked.connect(self._on_cancel)

        for b in (self.resume_btn, self.pause_btn, self.stop_btn, self.cancel_btn):
            bar.addWidget(b)
        bar.addStretch()
        self.root_layout.addLayout(bar)

        self.table = QTableWidget(0, 9, self)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Type", "Name", "Status", "Progress", "Found", "Errors", "Created", "Last Error"]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._load_selected_errors)
        self.root_layout.addWidget(self.table, 2)

        self.root_layout.addWidget(QLabel("Selected Job Error Log:", self))
        self.error_log_view = QPlainTextEdit(self)
        self.error_log_view.setReadOnly(True)
        self.error_log_view.setMaximumHeight(130)
        self.root_layout.addWidget(self.error_log_view, 1)

        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.job_manager"))
        self.subtitle_lbl.setText("Checkpointed background jobs with crash recovery and rate/concurrency control")

    def _selected_job_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return int(item.text()) if item else None

    def _on_resume_or_retry(self) -> None:
        jid = self._selected_job_id()
        if jid is None:
            self.notify("Select a job first.", "warning")
            return
        job = self.container.job_manager.get_job(jid)
        if job is None:
            return
        if job.status == JobStatus.RUNNING.value:
            self.container.job_manager.resume_job_signal(jid)
            return

        self.notify(f"Starting/resuming job #{jid} from checkpoint...", "info")
        self.runner.submit(
            lambda: self.container.job_manager.execute_job(jid),
            on_success=lambda res: (
                self.refresh_data(),
                self.notify(f"Job #{res.id} finished with status {res.status}.", "info"),
            ),
            on_error=lambda err: (self.refresh_data(), self.notify(err, "error")),
        )

    def _on_pause(self) -> None:
        jid = self._selected_job_id()
        if jid is not None:
            self.container.job_manager.pause_job(jid)
            self.refresh_data()
            self.notify(f"Job #{jid} paused.", "info")

    def _on_stop(self) -> None:
        jid = self._selected_job_id()
        if jid is not None:
            self.container.job_manager.stop_job(jid, reason="Stopped by Super Admin")
            self.refresh_data()
            self.notify(f"Job #{jid} stopped.", "warning")

    def _on_cancel(self) -> None:
        jid = self._selected_job_id()
        if jid is not None:
            self.container.job_manager.cancel_job(jid)
            self.refresh_data()
            self.notify(f"Job #{jid} canceled.", "warning")

    def _load_selected_errors(self) -> None:
        jid = self._selected_job_id()
        if jid is None:
            self.error_log_view.clear()
            return
        logs = self.container.job_manager.get_error_logs(jid)
        if not logs:
            self.error_log_view.setPlainText("No errors recorded for this job.")
            return
        lines = [
            f"[{lg.created_at.strftime('%Y-%m-%d %H:%M:%S')}] ({lg.error_code}) {lg.target}: {lg.message}"
            for lg in logs
        ]
        self.error_log_view.setPlainText("\n".join(lines))

    def refresh_data(self) -> None:
        jobs = self.container.job_manager.list_jobs()
        self.table.setRowCount(len(jobs))
        if not jobs:
            self.state_banner.show_empty("No background jobs yet.")
        else:
            self.state_banner.clear_state()

        for r, job in enumerate(jobs):
            self.table.setItem(r, 0, QTableWidgetItem(str(job.id)))
            self.table.setItem(r, 1, QTableWidgetItem(job.job_type))
            self.table.setItem(r, 2, QTableWidgetItem(job.name))
            self.table.setCellWidget(r, 3, StatusBadge(job.status, self))

            pb = QProgressBar(self)
            total = max(1, job.total_items)
            pct = min(100, int((job.processed_items / total) * 100)) if job.total_items > 0 else (
                100 if job.status == JobStatus.COMPLETED.value else 0
            )
            pb.setValue(pct)
            pb.setFormat(f"{job.processed_items}/{job.total_items} ({pct}%)")
            self.table.setCellWidget(r, 4, pb)

            self.table.setItem(r, 5, QTableWidgetItem(str(job.found_count)))
            self.table.setItem(r, 6, QTableWidgetItem(str(job.error_count)))
            self.table.setItem(
                r, 7, QTableWidgetItem(job.created_at.strftime("%Y-%m-%d %H:%M") if job.created_at else "")
            )
            self.table.setItem(r, 8, QTableWidgetItem(job.last_error or "-"))
