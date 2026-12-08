"""Modern SaaS Dark & Light QSS theme system for HanaMedia Email Finder Pro."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ThemeMode = Literal["dark", "light"]


@dataclass(frozen=True)
class ThemePalette:
    mode: ThemeMode
    bg_app: str
    bg_sidebar: str
    bg_card: str
    bg_elevated: str
    bg_input: str
    border: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    success: str
    warning: str
    danger: str
    info: str
    table_alt: str


DARK_PALETTE = ThemePalette(
    mode="dark",
    bg_app="#0B1120",
    bg_sidebar="#0F172A",
    bg_card="#151F32",
    bg_elevated="#1E293B",
    bg_input="#0F172A",
    border="#263449",
    text_primary="#F1F5F9",
    text_secondary="#CBD5E1",
    text_muted="#94A3B8",
    accent="#6366F1",
    accent_hover="#4F46E5",
    success="#10B981",
    warning="#F59E0B",
    danger="#EF4444",
    info="#38BDF8",
    table_alt="#111A2C",
)

LIGHT_PALETTE = ThemePalette(
    mode="light",
    bg_app="#F4F6FA",
    bg_sidebar="#FFFFFF",
    bg_card="#FFFFFF",
    bg_elevated="#F8FAFC",
    bg_input="#FFFFFF",
    border="#DCE3EE",
    text_primary="#0F172A",
    text_secondary="#334155",
    text_muted="#64748B",
    accent="#4F46E5",
    accent_hover="#4338CA",
    success="#059669",
    warning="#D97706",
    danger="#DC2626",
    info="#0284C7",
    table_alt="#F8FAFC",
)


class ThemeManager:
    """Produces consistent high-DPI QSS stylesheets for Dark and Light modes."""

    def __init__(self, mode: ThemeMode = "dark") -> None:
        self._mode: ThemeMode = mode

    @property
    def mode(self) -> ThemeMode:
        return self._mode

    @property
    def palette(self) -> ThemePalette:
        return DARK_PALETTE if self._mode == "dark" else LIGHT_PALETTE

    def set_mode(self, mode: ThemeMode) -> str:
        if mode in ("dark", "light"):
            self._mode = mode
        return self.build_qss()

    def build_qss(self) -> str:
        p = self.palette
        return f"""
QWidget {{
    background-color: {p.bg_app};
    color: {p.text_primary};
    font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background-color: {p.bg_app};
}}
QFrame#Sidebar {{
    background-color: {p.bg_sidebar};
    border-right: 1px solid {p.border};
}}
QFrame#TopBar {{
    background-color: {p.bg_sidebar};
    border-bottom: 1px solid {p.border};
}}
QFrame#Card, QGroupBox {{
    background-color: {p.bg_card};
    border: 1px solid {p.border};
    border-radius: 12px;
}}
QGroupBox {{
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: {p.text_primary};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    background-color: {p.bg_card};
}}
QLabel {{
    background: transparent;
}}
QLabel#PageTitle {{
    font-size: 20px;
    font-weight: 700;
    color: {p.text_primary};
}}
QLabel#PageSubtitle {{
    font-size: 12px;
    color: {p.text_muted};
}}
QLabel#SectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {p.text_primary};
}}
QLabel#MutedNote {{
    font-size: 12px;
    color: {p.text_muted};
    padding: 8px 12px;
    background-color: {p.bg_elevated};
    border: 1px solid {p.border};
    border-radius: 8px;
}}
QPushButton {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}}
QPushButton:hover {{
    border-color: {p.accent};
}}
QPushButton:disabled {{
    opacity: 0.5;
    color: {p.text_muted};
}}
QPushButton#PrimaryButton {{
    background-color: {p.accent};
    color: #FFFFFF;
    border: 1px solid {p.accent};
    font-weight: 600;
}}
QPushButton#PrimaryButton:hover {{
    background-color: {p.accent_hover};
    border-color: {p.accent_hover};
}}
QPushButton#DangerButton {{
    background-color: transparent;
    color: {p.danger};
    border: 1px solid {p.danger};
}}
QPushButton#DangerButton:hover {{
    background-color: {p.danger};
    color: #FFFFFF;
}}
QPushButton#NavButton {{
    background-color: transparent;
    color: {p.text_secondary};
    border: none;
    border-radius: 8px;
    padding: 10px 12px;
    text-align: left;
    font-weight: 500;
}}
QPushButton#NavButton:hover {{
    background-color: {p.bg_elevated};
    color: {p.text_primary};
}}
QPushButton#NavButton[active="true"] {{
    background-color: {p.accent};
    color: #FFFFFF;
    font-weight: 600;
}}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: {p.accent};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border: 1px solid {p.accent};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QCheckBox {{
    background: transparent;
    spacing: 8px;
    color: {p.text_secondary};
}}
QTableWidget, QTableView {{
    background-color: {p.bg_card};
    alternate-background-color: {p.table_alt};
    border: 1px solid {p.border};
    border-radius: 10px;
    gridline-color: {p.border};
    selection-background-color: {p.accent};
    selection-color: #FFFFFF;
}}
QHeaderView::section {{
    background-color: {p.bg_elevated};
    color: {p.text_secondary};
    border: none;
    border-bottom: 1px solid {p.border};
    padding: 8px 10px;
    font-weight: 600;
    font-size: 12px;
}}
QProgressBar {{
    background-color: {p.bg_elevated};
    border: 1px solid {p.border};
    border-radius: 6px;
    text-align: center;
    height: 16px;
    color: {p.text_primary};
    font-size: 11px;
}}
QProgressBar::chunk {{
    background-color: {p.accent};
    border-radius: 5px;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
}}
QScrollBar::handle:vertical {{
    background: {p.border};
    border-radius: 5px;
    min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QTabWidget::pane {{
    border: 1px solid {p.border};
    border-radius: 10px;
    background: {p.bg_card};
}}
QTabBar::tab {{
    background: {p.bg_elevated};
    color: {p.text_secondary};
    padding: 8px 16px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    margin-right: 4px;
}}
QTabBar::tab:selected {{
    background: {p.accent};
    color: #FFFFFF;
    font-weight: 600;
}}
"""
