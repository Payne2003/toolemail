"""Confirmation and Email Detail inspection dialogs."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.config.i18n import tr
from app.models.email_record import EmailRecord


def confirm_action(parent: QWidget, title: str, message: str) -> bool:
    reply = QMessageBox.question(
        parent,
        title,
        message,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return reply == QMessageBox.StandardButton.Yes


class EmailDetailDialog(QDialog):
    """Read-only modal displaying every metadata field of a stored EmailRecord."""

    def __init__(self, record: EmailRecord, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Email Details — {record.email}")
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        form = QFormLayout()
        fields = [
            ("ID", str(record.id)),
            ("Email", record.email),
            ("Domain", record.domain),
            ("Company", record.company or "-"),
            ("Website", record.website or "-"),
            ("Country", record.country or "-"),
            ("State", record.state or "-"),
            ("City", record.city or "-"),
            ("Industry", record.industry or "-"),
            ("Source URL", record.source_url or "-"),
            ("Verification Status", record.verification_status),
            ("Business Email", "Yes" if record.is_business_email else "No"),
            ("Disposable Domain", "Yes" if record.is_disposable else "No"),
            ("Collection Date", record.collection_date.isoformat() if record.collection_date else "-"),
            ("Last Verification", record.last_verification_date.isoformat() if record.last_verification_date else "-"),
            ("Job ID", str(record.job_id) if record.job_id is not None else "-"),
        ]
        for label, value in fields:
            val_lbl = QLabel(value, self)
            val_lbl.setWordWrap(True)
            form.addRow(f"<b>{label}:</b>", val_lbl)

        notes = QTextEdit(record.verification_notes or "-", self)
        notes.setReadOnly(True)
        notes.setMaximumHeight(90)
        form.addRow("<b>Verification Notes:</b>", notes)
        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch()
        close_btn = QPushButton(tr("btn.close"), self)
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        root.addLayout(row)
