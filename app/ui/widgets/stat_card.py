"""Dashboard KPI StatCard widget."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class StatCard(QFrame):
    """Clean SaaS KPI metric card."""

    def __init__(self, title: str, value: str = "0", accent: str = "#6366F1", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(88)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        self._title_lbl = QLabel(title, self)
        self._title_lbl.setStyleSheet("font-size: 12px; color: #94A3B8; font-weight: 500;")
        self._value_lbl = QLabel(value, self)
        self._value_lbl.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {accent};")

        layout.addWidget(self._title_lbl)
        layout.addWidget(self._value_lbl)

    def set_title(self, title: str) -> None:
        self._title_lbl.setText(title)

    def set_value(self, value: int | str) -> None:
        self._value_lbl.setText(f"{value:,}" if isinstance(value, int) else str(value))
