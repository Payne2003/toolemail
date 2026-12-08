"""Base page class shared across all 10 application views."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.services.container import ServiceContainer
from app.workers.qt_workers import AsyncTaskRunner


class BasePage(QWidget):
    """Standardized page shell with header, container, worker runner, and toast callback."""

    def __init__(
        self,
        container: ServiceContainer,
        runner: AsyncTaskRunner,
        notify: Callable[[str, str], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.container = container
        self.runner = runner
        self.notify = notify

        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(20, 18, 20, 18)
        self.root_layout.setSpacing(14)

        self.header_row = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title_lbl = QLabel("", self)
        self.title_lbl.setObjectName("PageTitle")
        self.subtitle_lbl = QLabel("", self)
        self.subtitle_lbl.setObjectName("PageSubtitle")
        title_col.addWidget(self.title_lbl)
        title_col.addWidget(self.subtitle_lbl)
        self.header_row.addLayout(title_col)
        self.header_row.addStretch()
        self.root_layout.addLayout(self.header_row)

    def refresh_data(self) -> None:
        """Override to refresh live data from repositories."""

    def retranslate(self) -> None:
        """Override to update strings when switching Vietnamese/English."""
