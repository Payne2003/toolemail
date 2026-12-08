"""08. Export Manager page (XLSX, CSV, TXT, JSON with filter scopes, folder picker, progress bar)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
)

from app.config.i18n import tr
from app.modules.export_manager.exporter import ExportFormat
from app.repositories.email_repo import EmailFilter
from app.ui.pages.base_page import BasePage


class ExportPage(BasePage):
    """Formula-injection-safe export wizard supporting XLSX, CSV, TXT, and JSON."""

    progress_changed = Signal(int, int)

    def __init__(self, container, runner, notify, parent=None) -> None:
        super().__init__(container, runner, notify, parent)
        self._selected_ids: list[int] = []
        self.progress_changed.connect(self._update_progress)

        self.export_btn = QPushButton(tr("btn.export"), self)
        self.export_btn.setObjectName("PrimaryButton")
        self.export_btn.clicked.connect(self._on_export)
        self.header_row.addWidget(self.export_btn)

        card = QFrame(self)
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 16, 16, 16)
        form.setSpacing(12)

        self.format_combo = QComboBox(self)
        self.format_combo.addItem("Excel Workbook (.xlsx)", ExportFormat.XLSX)
        self.format_combo.addItem("CSV UTF-8 (.csv)", ExportFormat.CSV)
        self.format_combo.addItem("Plain Text Email List (.txt)", ExportFormat.TXT)
        self.format_combo.addItem("Structured JSON (.json)", ExportFormat.JSON)

        self.scope_combo = QComboBox(self)
        self.scope_combo.addItem("All Permitted Records", "all")
        self.scope_combo.addItem("Filter by Domain", "domain")
        self.scope_combo.addItem("Filter by Country", "country")
        self.scope_combo.addItem("Filter by Industry", "industry")
        self.scope_combo.addItem("Filter by Verification Status", "status")
        self.scope_combo.addItem("Filter by Job ID", "job")
        self.scope_combo.addItem("Selected Records from Database", "selected")

        self.filter_value_edit = QLineEdit(self)
        self.filter_value_edit.setPlaceholderText("e.g., United States, MX AVAILABLE, example.com, or Job ID")

        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(str(container.settings.default_export_dir), self)
        browse_btn = QPushButton(tr("btn.browse"), self)
        browse_btn.clicked.connect(self._on_browse)
        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(browse_btn)

        self.prefix_edit = QLineEdit("hanamedia_emails", self)

        form.addRow(tr("export.format"), self.format_combo)
        form.addRow(tr("export.scope"), self.scope_combo)
        form.addRow(tr("export.filter_value"), self.filter_value_edit)
        form.addRow(tr("export.directory"), dir_row)
        form.addRow("Filename Prefix", self.prefix_edit)
        self.root_layout.addWidget(card)

        note = QLabel(tr("export.security_note"), self)
        note.setObjectName("MutedNote")
        note.setWordWrap(True)
        self.root_layout.addWidget(note)

        self.progress = QProgressBar(self)
        self.progress.setValue(0)
        self.root_layout.addWidget(self.progress)

        self.result_lbl = QLabel("", self)
        self.result_lbl.setWordWrap(True)
        self.root_layout.addWidget(self.result_lbl)
        self.root_layout.addStretch()

        self.retranslate()

    def set_selected_ids(self, ids: list[int]) -> None:
        self._selected_ids = list(ids)
        idx = self.scope_combo.findData("selected")
        if idx >= 0:
            self.scope_combo.setCurrentIndex(idx)
        self.filter_value_edit.setText(f"{len(ids)} record(s) selected")

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("nav.export"))
        self.subtitle_lbl.setText("XLSX • CSV • TXT • JSON with formula-injection protection")

    def _on_browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Export Directory", self.dir_edit.text())
        if folder:
            self.dir_edit.setText(folder)

    def _update_progress(self, current: int, total: int) -> None:
        pct = 100 if total <= 0 else min(100, int((current / total) * 100))
        self.progress.setValue(pct)
        self.progress.setFormat(f"{current}/{total} ({pct}%)")

    def _build_filter(self) -> EmailFilter:
        scope = str(self.scope_combo.currentData())
        val = self.filter_value_edit.text().strip()
        flt = EmailFilter()
        if scope == "domain":
            flt.domain = val
        elif scope == "country":
            flt.country = val
        elif scope == "industry":
            flt.industry = val
        elif scope == "status":
            flt.verification_status = val
        elif scope == "job" and val.isdigit():
            flt.job_id = int(val)
        elif scope == "selected":
            flt.selected_ids = list(self._selected_ids)
        return flt

    def _on_export(self) -> None:
        out_dir = Path(self.dir_edit.text().strip() or str(self.container.settings.default_export_dir))
        fmt: ExportFormat = self.format_combo.currentData()
        flt = self._build_filter()
        prefix = self.prefix_edit.text().strip() or "hanamedia_emails"

        self.export_btn.setEnabled(False)
        self.progress.setValue(0)
        self.result_lbl.setText("Exporting...")

        self.runner.submit(
            lambda: self.container.export_manager.export_emails(
                output_dir=out_dir,
                fmt=fmt,
                flt=flt,
                filename_prefix=prefix,
                progress_cb=lambda c, t: self.progress_changed.emit(c, t),
            ),
            on_success=self._on_export_ok,
            on_error=lambda err: (self.result_lbl.setText(f"Error: {err}"), self.notify(err, "error")),
            on_done=lambda: self.export_btn.setEnabled(True),
        )

    def _on_export_ok(self, res) -> None:
        self.progress.setValue(100)
        self.result_lbl.setText(f"Exported {res.row_count} row(s) to: {res.file_path}")
        self.notify(f"Exported {res.row_count} row(s) -> {res.file_path.name}", "success")
