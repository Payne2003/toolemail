"""Collapsible 10-item Modern SaaS navigation sidebar."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app import APP_VERSION
from app.config.i18n import tr
from app.utils.icons import svg_icon

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("dashboard", "nav.dashboard", "dashboard"),
    ("domain_finder", "nav.domain_finder", "domain"),
    ("country_finder", "nav.country_finder", "country"),
    ("proxy_manager", "nav.proxy_manager", "proxy"),
    ("email_verify", "nav.email_verify", "verify"),
    ("database", "nav.database", "database"),
    ("job_manager", "nav.job_manager", "jobs"),
    ("export", "nav.export", "export"),
    ("cloudflare_email", "nav.cloudflare_email", "cloud"),
    ("settings", "nav.settings", "settings"),
    ("audit_logs", "nav.audit_logs", "audit"),
]


class SidebarWidget(QFrame):
    """Collapsible navigation rail with all 11 HanaMedia Email Finder Pro sections."""

    page_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self._collapsed = False
        self._active_key = "dashboard"
        self._buttons: dict[str, QPushButton] = {}
        self.setFixedWidth(236)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 14, 10, 14)
        root.setSpacing(6)

        header = QHBoxLayout()
        self._brand_lbl = QLabel("HanaMedia Pro", self)
        self._brand_lbl.setStyleSheet("font-size: 15px; font-weight: 700; padding-left: 6px;")
        self._toggle_btn = QPushButton("", self)
        self._toggle_btn.setFixedSize(32, 32)
        self._toggle_btn.setIcon(svg_icon("menu", "#94A3B8", 16))
        self._toggle_btn.setToolTip("Collapse / Expand Sidebar")
        self._toggle_btn.clicked.connect(self.toggle_collapse)
        header.addWidget(self._brand_lbl)
        header.addStretch()
        header.addWidget(self._toggle_btn)
        root.addLayout(header)
        root.addSpacing(8)

        for key, tr_key, icon_name in NAV_ITEMS:
            btn = QPushButton(tr(tr_key), self)
            btn.setObjectName("NavButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setIconSize(QSize(18, 18))
            btn.setIcon(svg_icon(icon_name, "#94A3B8", 18))
            btn.clicked.connect(lambda _checked=False, k=key: self.select_page(k))
            self._buttons[key] = btn
            root.addWidget(btn)

        root.addStretch()
        self._version_lbl = QLabel(f"v{APP_VERSION} • Super Admin", self)
        self._version_lbl.setStyleSheet("font-size: 11px; color: #64748B; padding-left: 8px;")
        root.addWidget(self._version_lbl)

        self.select_page("dashboard", emit=False)

    def select_page(self, key: str, *, emit: bool = True) -> None:
        self._active_key = key
        for k, _, icon_name in NAV_ITEMS:
            btn = self._buttons[k]
            is_active = k == key
            btn.setProperty("active", "true" if is_active else "false")
            btn.setIcon(svg_icon(icon_name, "#FFFFFF" if is_active else "#94A3B8", 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if emit:
            self.page_selected.emit(key)

    def toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        self.setFixedWidth(64 if self._collapsed else 236)
        self._brand_lbl.setVisible(not self._collapsed)
        self._version_lbl.setVisible(not self._collapsed)
        self.retranslate()

    def retranslate(self) -> None:
        for key, tr_key, _ in NAV_ITEMS:
            btn = self._buttons[key]
            text = tr(tr_key)
            btn.setToolTip(text)
            btn.setText("" if self._collapsed else f"  {text}")
