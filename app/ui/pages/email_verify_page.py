"""05. Email Verification page (syntax, domain, DNS/MX, disposable, dedup, optional licensed provider)."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.auth.models import SensitiveAction
from app.config.i18n import tr
from app.models.email_record import VerificationStatus
from app.models.job import JobType
from app.repositories.email_repo import EmailFilter
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget
from app.ui.widgets.status_badge import StatusBadge


class EmailVerifyPage(BasePage):
    """Technical email verifier distinguishing DNS/MX checks from mailbox verification."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)

        self.verify_input_btn = QPushButton(tr("btn.verify"), self)
        self.verify_input_btn.setObjectName("PrimaryButton")
        self.verify_input_btn.clicked.connect(self._on_verify_manual)

        self.verify_db_btn = QPushButton("Verify Unverified DB Records", self)
        self.verify_db_btn.clicked.connect(self._on_verify_db_unverified)

        self.header_row.addWidget(self.verify_db_btn)
        self.header_row.addWidget(self.verify_input_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        note = QLabel(tr("verify.note"), self)
        note.setObjectName("MutedNote")
        note.setWordWrap(True)
        self.root_layout.addWidget(note)

        card = QFrame(self)
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        self.input_edit = QPlainTextEdit(self)
        self.input_edit.setPlaceholderText("Enter one email per line (e.g., info@company.com)...")
        self.input_edit.setMaximumHeight(120)
        cl.addWidget(self.input_edit)

        row = QHBoxLayout()
        self.provider_chk = QCheckBox("Use configured licensed verification provider API (if set)", self)
        row.addWidget(self.provider_chk)
        row.addStretch()
        cl.addLayout(row)
        self.root_layout.addWidget(card)

        self.table = QTableWidget(0, 6, self)
        self.table.setHorizontalHeaderLabels(["Email", "Domain", "Status", "Business", "Disposable", "Technical Notes"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.root_layout.addWidget(self.table, 1)

        self.retranslate()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.email_verify"))
        self.subtitle_lbl.setText("Syntax • Domain • DNS • MX • Disposable • Deduplication")

    def _on_verify_manual(self) -> None:
        lines = [ln.strip() for ln in self.input_edit.toPlainText().splitlines() if ln.strip()]
        if not lines:
            self.notify("Enter at least one email address to verify.", "warning")
            return
        use_provider = self.provider_chk.isChecked()
        self.verify_input_btn.setEnabled(False)
        self.state_banner.show_loading(f"Verifying {len(lines)} email(s)...")

        async def _run():
            await self.container.auth_manager.require_server_authorization(
                SensitiveAction.EMAIL_VERIFY, {"count": len(lines)}
            )
            seen: set[str] = set()
            results = []
            for raw in lines:
                res = await self.container.email_verifier.verify_one(
                    raw, seen_in_batch=seen, use_provider_api=use_provider
                )
                results.append(res)
            self.container.audit_service.log("email.verify_batch", details=f"Checked {len(results)} emails")
            return results

        self.runner.submit(
            _run,
            on_success=self._populate_results,
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.verify_input_btn.setEnabled(True),
        )

    def _populate_results(self, results) -> None:
        self.state_banner.clear_state()
        self.table.setRowCount(len(results))
        for r, item in enumerate(results):
            self.table.setItem(r, 0, QTableWidgetItem(item.normalized_email))
            self.table.setItem(r, 1, QTableWidgetItem(item.domain or "-"))
            self.table.setCellWidget(r, 2, StatusBadge(item.status.value, self))
            self.table.setItem(r, 3, QTableWidgetItem("Yes" if item.is_business_email else "No"))
            self.table.setItem(r, 4, QTableWidgetItem("Yes" if item.is_disposable else "No"))
            self.table.setItem(r, 5, QTableWidgetItem(item.notes))
        self.notify(f"Verified {len(results)} email address(es).", "success")

    def _on_verify_db_unverified(self) -> None:
        unverified = self.container.email_repo.list_all_matching(
            EmailFilter(verification_status=VerificationStatus.UNVERIFIED.value)
        )
        if not unverified:
            self.notify("No UNVERIFIED emails found in database.", "info")
            return
        ids = [r.id for r in unverified]
        use_provider = self.provider_chk.isChecked()
        self.verify_db_btn.setEnabled(False)
        self.state_banner.show_loading(f"Running background verification job for {len(ids)} DB record(s)...")

        async def _run():
            job = await self.container.job_manager.create_job(
                job_type=JobType.EMAIL_VERIFICATION,
                name=f"Verify {len(ids)} DB Emails",
                params={"email_ids": ids, "use_provider_api": use_provider},
                total_items=len(ids),
            )
            return await self.container.job_manager.execute_job(job.id)

        self.runner.submit(
            _run,
            on_success=lambda job: (
                self.state_banner.clear_state(),
                self.notify(f"Verification job #{job.id} {job.status} ({job.processed_items}/{job.total_items}).", "success"),
            ),
            on_error=lambda err: (self.state_banner.show_error(err), self.notify(err, "error")),
            on_done=lambda: self.verify_db_btn.setEnabled(True),
        )
