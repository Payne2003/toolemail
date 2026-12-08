"""02. Domain Email Finder page."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.config.i18n import tr
from app.models.job import JobType
from app.modules.domain_finder.parser import DomainTarget, parse_domain_file, parse_domain_text
from app.ui.pages.base_page import BasePage
from app.ui.widgets.empty_state import StateOverlayWidget


class DomainFinderPage(BasePage):
    """Domain & Website B2B contact finder supporting manual input and TXT/CSV/XLSX imports."""

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)
        self._imported_targets: list[DomainTarget] = []

        self.import_btn = QPushButton(tr("btn.import") + " (TXT/CSV/XLSX)", self)
        self.import_btn.clicked.connect(self._on_import_file)
        self.start_btn = QPushButton(tr("btn.start"), self)
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.clicked.connect(self._on_start_job)
        self.header_row.addWidget(self.import_btn)
        self.header_row.addWidget(self.start_btn)

        self.state_banner = StateOverlayWidget(self)
        self.root_layout.addWidget(self.state_banner)

        input_card = QFrame(self)
        input_card.setObjectName("Card")
        ic_layout = QVBoxLayout(input_card)
        ic_layout.setContentsMargins(14, 12, 14, 12)
        ic_layout.setSpacing(10)

        self.domains_edit = QPlainTextEdit(self)
        self.domains_edit.setPlaceholderText(tr("domain.input_hint"))
        self.domains_edit.setMinimumHeight(110)
        self.domains_edit.setMaximumHeight(160)
        ic_layout.addWidget(self.domains_edit)

        opts = QGridLayout()
        self.depth_spin = QSpinBox(self)
        self.depth_spin.setRange(0, 5)
        self.depth_spin.setValue(container.settings.default_max_depth)

        self.pages_spin = QSpinBox(self)
        self.pages_spin.setRange(1, 100)
        self.pages_spin.setValue(container.settings.default_max_pages)

        self.rate_spin = QDoubleSpinBox(self)
        self.rate_spin.setRange(0.2, 10.0)
        self.rate_spin.setSingleStep(0.5)
        self.rate_spin.setValue(container.settings.default_rate_limit_rps)

        self.require_us_proxy_chk = QCheckBox(tr("domain.require_us_proxy"), self)
        self.use_playwright_chk = QCheckBox(tr("domain.use_playwright"), self)
        self.use_playwright_chk.setChecked(container.settings.enable_playwright)

        opts.addWidget(QLabel(tr("domain.max_depth"), self), 0, 0)
        opts.addWidget(self.depth_spin, 0, 1)
        opts.addWidget(QLabel(tr("domain.max_pages"), self), 0, 2)
        opts.addWidget(self.pages_spin, 0, 3)
        opts.addWidget(QLabel(tr("domain.rate_limit"), self), 0, 4)
        opts.addWidget(self.rate_spin, 0, 5)
        opts.addWidget(self.require_us_proxy_chk, 1, 0, 1, 3)
        opts.addWidget(self.use_playwright_chk, 1, 3, 1, 3)
        ic_layout.addLayout(opts)
        self.root_layout.addWidget(input_card)

        note = QLabel(
            "Priority B2B prefixes: info@, contact@, support@, sales@, business@, marketing@, office@, service@. "
            "Respects robots.txt, SSRF protection, and never guesses personal emails.",
            self,
        )
        note.setObjectName("MutedNote")
        note.setWordWrap(True)
        self.root_layout.addWidget(note)

        # Recent discovered domain emails preview table
        self.table = QTableWidget(0, 6, self)
        self.table.setHorizontalHeaderLabels(["Email", "Domain", "Company", "Source URL", "Status", "Collected"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.root_layout.addWidget(self.table, 1)

        self.retranslate()
        self.refresh_data()

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.domain_finder"))
        self.subtitle_lbl.setText("Contact / About / Support / Footer compliant extraction")
        self.domains_edit.setPlaceholderText(tr("domain.input_hint"))
        self.start_btn.setText(tr("btn.start"))

    def _on_import_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Domains / Websites",
            "",
            "Domain Files (*.txt *.csv *.xlsx);;All Files (*)",
        )
        if not file_path:
            return
        try:
            targets = parse_domain_file(Path(file_path))
            self._imported_targets = targets
            self.domains_edit.setPlainText("\n".join(t.start_url for t in targets))
            self.notify(f"Imported {len(targets)} valid domain(s) from {Path(file_path).name}.", "success")
        except Exception as exc:  # noqa: BLE001
            self.notify(str(exc), "error")

    def _collect_targets(self) -> list[DomainTarget]:
        manual = parse_domain_text(self.domains_edit.toPlainText())
        imported_map = {t.domain: t for t in self._imported_targets}
        merged: list[DomainTarget] = []
        for t in manual:
            merged.append(imported_map.get(t.domain, t))
        return merged

    def _on_start_job(self) -> None:
        targets = self._collect_targets()
        if not targets:
            self.notify("Please enter or import at least one valid domain/website.", "warning")
            return

        params = {
            "targets": [
                {
                    "domain": t.domain,
                    "start_url": t.start_url,
                    "company": t.company,
                    "country": t.country,
                    "state": t.state,
                    "city": t.city,
                    "industry": t.industry,
                }
                for t in targets
            ],
            "max_depth": self.depth_spin.value(),
            "max_pages": self.pages_spin.value(),
            "rate_limit_rps": self.rate_spin.value(),
            "require_proxy": self.require_us_proxy_chk.isChecked(),
            "required_country": "US" if self.require_us_proxy_chk.isChecked() else "",
            "use_playwright": self.use_playwright_chk.isChecked(),
        }
        job_name = f"Domain Crawl ({len(targets)} domains)"
        self.start_btn.setEnabled(False)
        self.state_banner.show_loading(f"Running {job_name}...")

        async def _create_and_run():
            job = await self.container.job_manager.create_job(
                job_type=JobType.DOMAIN_FINDER,
                name=job_name,
                params=params,
                total_items=len(targets),
            )
            return await self.container.job_manager.execute_job(job.id)

        self.runner.submit(
            _create_and_run,
            on_success=self._on_job_finished,
            on_error=self._on_job_error,
            on_done=lambda: self.start_btn.setEnabled(True),
        )

    def _on_job_finished(self, job) -> None:
        self.state_banner.clear_state()
        self.refresh_data()
        level = "success" if job.status == "COMPLETED" else "warning"
        self.notify(
            f"Job #{job.id} {job.status}: found {job.found_count} new email(s), {job.duplicate_count} duplicate(s).",
            level,
        )

    def _on_job_error(self, msg: str) -> None:
        self.state_banner.show_error(msg)
        self.notify(msg, "error")

    def refresh_data(self) -> None:
        from app.repositories.email_repo import EmailFilter

        paged = self.container.email_repo.list_paged(EmailFilter(page=1, page_size=50))
        self.table.setRowCount(len(paged.items))
        for r, item in enumerate(paged.items):
            self.table.setItem(r, 0, QTableWidgetItem(item.email))
            self.table.setItem(r, 1, QTableWidgetItem(item.domain))
            self.table.setItem(r, 2, QTableWidgetItem(item.company))
            self.table.setItem(r, 3, QTableWidgetItem(item.source_url))
            self.table.setItem(r, 4, QTableWidgetItem(item.verification_status))
            self.table.setItem(
                r, 5, QTableWidgetItem(item.collection_date.strftime("%Y-%m-%d %H:%M") if item.collection_date else "")
            )
