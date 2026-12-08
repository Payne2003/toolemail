"""Non-blocking toast notification overlay widget."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

_LEVEL_STYLES = {
    "info": ("#1E293B", "#38BDF8", "#F8FAFC"),
    "success": ("#064E3B", "#10B981", "#ECFDF5"),
    "warning": ("#78350F", "#F59E0B", "#FFFBEB"),
    "error": ("#7F1D1D", "#EF4444", "#FEF2F2"),
}


class ToastManager(QFrame):
    """Floating toast banner anchored to the bottom-right of the main window."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("ToastBanner")
        self.setWindowFlags(Qt.WindowType.SubWindow)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        self._label = QLabel("", self)
        self._label.setWordWrap(True)
        layout.addWidget(self._label)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_toast(self, message: str, level: str = "info", duration_ms: int = 4000) -> None:
        bg, border, fg = _LEVEL_STYLES.get(level, _LEVEL_STYLES["info"])
        self.setStyleSheet(
            f"QFrame#ToastBanner {{ background-color: {bg}; border: 1px solid {border}; border-radius: 10px; }}"
            f"QLabel {{ color: {fg}; font-weight: 500; background: transparent; }}"
        )
        self._label.setText(message)
        self.adjustSize()
        self.setFixedWidth(min(440, max(260, self.sizeHint().width() + 24)))
        self.adjustSize()
        self._reposition()
        self.raise_()
        self.show()
        self._timer.start(duration_ms)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 20
        x = max(margin, parent.width() - self.width() - margin)
        y = max(margin, parent.height() - self.height() - margin)
        self.move(x, y)
