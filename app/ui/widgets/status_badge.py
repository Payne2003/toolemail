"""Colored pill status badge widget for email verification, proxy health, and job states."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

_BADGE_COLORS: dict[str, tuple[str, str]] = {
    "ONLINE": ("#064E3B", "#34D399"),
    "ACTIVE": ("#064E3B", "#34D399"),
    "CATCH_ALL_ACTIVE": ("#064E3B", "#34D399"),
    "CATCH_ALL": ("#0F3D3E", "#2DD4BF"),
    "CLOUDFLARE_API": ("#1E3A5F", "#60A5FA"),
    "VERIFIED": ("#064E3B", "#34D399"),
    "READY": ("#064E3B", "#34D399"),
    "ENABLED": ("#064E3B", "#34D399"),
    "DELIVERED": ("#064E3B", "#34D399"),
    "FORWARDED": ("#064E3B", "#34D399"),
    "COMPLETED": ("#064E3B", "#34D399"),
    "SUCCESS": ("#064E3B", "#34D399"),
    "VERIFIED BY PROVIDER": ("#064E3B", "#34D399"),
    "DISABLED": ("#475569", "#CBD5E1"),
    "DROPPED": ("#7F1D1D", "#FCA5A5"),
    "MX AVAILABLE": ("#0F3D3E", "#2DD4BF"),
    "DOMAIN VALID": ("#1E3A5F", "#60A5FA"),
    "SYNTAX VALID": ("#1E3A5F", "#93C5FD"),
    "RUNNING": ("#312E81", "#A5B4FC"),
    "PENDING": ("#334155", "#CBD5E1"),
    "PAUSED": ("#78350F", "#FBBF24"),
    "UNVERIFIED": ("#334155", "#CBD5E1"),
    "UNCHECKED": ("#334155", "#CBD5E1"),
    "UNKNOWN LOCATION": ("#78350F", "#FBBF24"),
    "DUPLICATE": ("#78350F", "#FBBF24"),
    "TIMEOUT": ("#7C2D12", "#FB923C"),
    "OFFLINE": ("#7F1D1D", "#FCA5A5"),
    "AUTH FAILED": ("#7F1D1D", "#FCA5A5"),
    "INVALID": ("#7F1D1D", "#FCA5A5"),
    "FAILED": ("#7F1D1D", "#FCA5A5"),
    "CANCELED": ("#475569", "#E2E8F0"),
    "STOPPED": ("#7C2D12", "#FDBA74"),
}


class StatusBadge(QLabel):
    """Compact semantic pill badge."""

    def __init__(self, status: str, parent: QWidget | None = None) -> None:
        super().__init__(status, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(status)

    def set_status(self, status: str) -> None:
        key = str(status or "").strip().upper()
        bg, fg = _BADGE_COLORS.get(key, ("#334155", "#E2E8F0"))
        self.setText(key or "N/A")
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border-radius: 10px; "
            f"padding: 3px 9px; font-size: 11px; font-weight: 600;"
        )
