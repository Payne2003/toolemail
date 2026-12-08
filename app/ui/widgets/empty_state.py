"""Reusable Loading / Empty / Error state banner widget."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget


class StateOverlayWidget(QFrame):
    """Displays clean Loading, Empty, or Error states inline above tables/panels."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StateBanner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        self._label = QLabel("", self)
        self._label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._label.setWordWrap(True)
        layout.addWidget(self._label)
        self.hide()

    def show_loading(self, message: str) -> None:
        self.setStyleSheet(
            "QFrame#StateBanner { background: #1E293B; border: 1px solid #38BDF8; border-radius: 8px; }"
            "QLabel { color: #BAE6FD; background: transparent; }"
        )
        self._label.setText(f"⏳ {message}")
        self.show()

    def show_empty(self, message: str) -> None:
        self.setStyleSheet(
            "QFrame#StateBanner { background: transparent; border: 1px dashed #475569; border-radius: 8px; }"
            "QLabel { color: #94A3B8; background: transparent; }"
        )
        self._label.setText(message)
        self.show()

    def show_error(self, message: str) -> None:
        self.setStyleSheet(
            "QFrame#StateBanner { background: #450A0A; border: 1px solid #EF4444; border-radius: 8px; }"
            "QLabel { color: #FECACA; background: transparent; }"
        )
        self._label.setText(f"⚠ {message}")
        self.show()

    def clear_state(self) -> None:
        self.hide()
