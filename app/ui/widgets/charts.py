"""Lightweight high-DPI QPainter charts (Country Bar Chart & Collection Time-Series Chart)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class _BarCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._data: list[tuple[str, int]] = []
        self.setMinimumHeight(210)

    def set_data(self, items: list[tuple[str, int]]) -> None:
        self._data = items
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        if not self._data:
            p.setPen(QColor("#94A3B8"))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "No data yet")
            return

        max_val = max((v for _, v in self._data), default=1) or 1
        pad_left, pad_right, pad_top, pad_bottom = 12, 52, 10, 10
        row_h = max(24, (h - pad_top - pad_bottom) // max(1, len(self._data)))
        label_w = 120
        bar_area_w = max(40, w - pad_left - pad_right - label_w)

        font = QFont()
        font.setPointSize(9)
        p.setFont(font)

        for idx, (label, val) in enumerate(self._data[:8]):
            y = pad_top + idx * row_h
            bar_h = max(12, row_h - 10)
            p.setPen(QColor("#94A3B8"))
            p.drawText(
                QRectF(pad_left, y, label_w - 8, bar_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                label[:16],
            )
            bar_w = max(4.0, (val / max_val) * bar_area_w)
            bar_rect = QRectF(pad_left + label_w, y, bar_w, bar_h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#6366F1"))
            p.drawRoundedRect(bar_rect, 4, 4)

            p.setPen(QColor("#CBD5E1"))
            p.drawText(
                QRectF(bar_rect.right() + 6, y, 42, bar_h),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                str(val),
            )


class _LineCanvas(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._data: list[tuple[str, int]] = []
        self.setMinimumHeight(210)

    def set_data(self, items: list[tuple[str, int]]) -> None:
        self._data = items
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        if not self._data:
            p.setPen(QColor("#94A3B8"))
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "No data yet")
            return

        pad_l, pad_r, pad_t, pad_b = 38, 16, 16, 28
        plot_w = max(20, w - pad_l - pad_r)
        plot_h = max(20, h - pad_t - pad_b)
        max_val = max((v for _, v in self._data), default=1) or 1

        # Horizontal grid lines
        p.setPen(QPen(QColor(148, 163, 184, 45), 1))
        for step in range(4):
            gy = pad_t + plot_h * (step / 3)
            p.drawLine(QPointF(pad_l, gy), QPointF(pad_l + plot_w, gy))

        n = len(self._data)
        pts: list[QPointF] = []
        for idx, (_lbl, val) in enumerate(self._data):
            x = pad_l + (plot_w * idx / max(1, n - 1))
            y = pad_t + plot_h - (val / max_val) * plot_h
            pts.append(QPointF(x, y))

        if len(pts) >= 2:
            path = QPainterPath()
            path.moveTo(pts[0])
            for pt in pts[1:]:
                path.lineTo(pt)
            p.setPen(QPen(QColor("#10B981"), 2.4))
            p.drawPath(path)

        p.setBrush(QColor("#10B981"))
        p.setPen(Qt.PenStyle.NoPen)
        for pt in pts:
            p.drawEllipse(pt, 3.5, 3.5)

        font = QFont()
        font.setPointSize(8)
        p.setFont(font)
        p.setPen(QColor("#94A3B8"))
        # Y-axis labels
        p.drawText(QRectF(2, pad_t - 6, pad_l - 6, 16), Qt.AlignmentFlag.AlignRight, str(max_val))
        p.drawText(QRectF(2, pad_t + plot_h - 8, pad_l - 6, 16), Qt.AlignmentFlag.AlignRight, "0")
        # Sparse X-axis labels
        step_x = max(1, n // 5)
        for idx in range(0, n, step_x):
            x = pts[idx].x()
            p.drawText(
                QRectF(x - 22, pad_t + plot_h + 6, 44, 18),
                Qt.AlignmentFlag.AlignCenter,
                self._data[idx][0],
            )


class BarChartWidget(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        self._title = QLabel(title, self)
        self._title.setObjectName("SectionTitle")
        self._canvas = _BarCanvas(self)
        layout.addWidget(self._title)
        layout.addWidget(self._canvas)

    def set_title(self, title: str) -> None:
        self._title.setText(title)

    def set_data(self, items: list[tuple[str, int]]) -> None:
        self._canvas.set_data(items)


class LineChartWidget(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        self._title = QLabel(title, self)
        self._title.setObjectName("SectionTitle")
        self._canvas = _LineCanvas(self)
        layout.addWidget(self._title)
        layout.addWidget(self._canvas)

    def set_title(self, title: str) -> None:
        self._title.setText(title)

    def set_data(self, items: list[tuple[str, int]]) -> None:
        self._canvas.set_data(items)
