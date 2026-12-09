"""PySide6 GUI tests (offscreen) verifying LoginDialog, MainWindow, all 10 pages, theme, i18n, and clean open/close."""

from __future__ import annotations

import pytest

from app.config.i18n import I18n
from app.ui.dialogs.login_dialog import LoginDialog
from app.ui.themes.theme_manager import ThemeManager
from app.ui.windows.main_window import MainWindow
from app.workers.qt_workers import AsyncTaskRunner


@pytest.mark.gui
def test_login_dialog_renders_and_blocks_empty_submit(qtbot, container) -> None:
    runner = AsyncTaskRunner()
    dlg = LoginDialog(container, runner)
    qtbot.addWidget(dlg)
    dlg.show()

    dlg.email_edit.setText("")
    dlg.password_edit.setText("")
    dlg.login_btn.click()

    assert dlg.error_lbl.isVisible()
    assert not container.auth_manager.is_authenticated
    dlg.close()
    runner.wait_for_shutdown(2000)


@pytest.mark.gui
def test_login_dialog_super_admin_flow(qtbot, container) -> None:
    runner = AsyncTaskRunner()
    dlg = LoginDialog(container, runner)
    qtbot.addWidget(dlg)
    dlg.show()

    dlg.email_edit.setText("superadmin@hanamedia.vn")
    dlg.password_edit.setText("TestPassword!2026")
    dlg.login_btn.click()

    qtbot.waitUntil(lambda: container.auth_manager.is_authenticated, timeout=5000)
    assert container.auth_manager.current_user is not None
    assert container.auth_manager.current_user.role == "SUPER_ADMIN"
    runner.wait_for_shutdown(2000)


@pytest.mark.gui
async def test_main_window_all_10_pages_theme_language_and_clean_reopen(qtbot, authed_container) -> None:
    runner = AsyncTaskRunner()
    theme = ThemeManager("dark")
    win = MainWindow(authed_container, runner, theme)
    qtbot.addWidget(win)
    win.show()

    # Visit all 11 pages via sidebar navigation
    expected_pages = [
        "dashboard",
        "domain_finder",
        "country_finder",
        "proxy_manager",
        "email_verify",
        "database",
        "job_manager",
        "export",
        "cloudflare_email",
        "settings",
        "audit_logs",
    ]
    assert list(win.pages.keys()) == expected_pages
    cf_page = win.pages["cloudflare_email"]
    assert cf_page.domain_edit.text() == "xaykenhyoutube.vn"
    assert cf_page.bulk_prefix_edit.text() == "project"
    assert cf_page.bulk_count_spin.value() == 100
    assert "project001@xaykenhyoutube.vn" in cf_page.bulk_preview_lbl.text()
    for key in expected_pages:
        win.sidebar.select_page(key)
        assert win.stack.currentWidget() is win.pages[key]

    # Sidebar collapse & expand
    w_expanded = win.sidebar.width()
    win.sidebar.toggle_collapse()
    assert win.sidebar.width() < w_expanded
    win.sidebar.toggle_collapse()
    assert win.sidebar.width() == w_expanded

    # Theme toggle Dark -> Light -> Dark
    win.toggle_theme()
    assert theme.mode == "light"
    win.toggle_theme()
    assert theme.mode == "dark"

    # Language switch VI -> EN -> VI
    win.apply_language("en")
    assert I18n.language() == "en"
    win.apply_language("vi")
    assert I18n.language() == "vi"

    # Clean close & verify no crash
    win.close()
    runner.wait_for_shutdown(2000)
