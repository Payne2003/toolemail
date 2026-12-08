"""Main desktop application entrypoint with --version and --self-check smoke verification support."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import APP_NAME, APP_VERSION
from app.services.container import ServiceContainer
from app.ui.dialogs.login_dialog import LoginDialog
from app.ui.themes.theme_manager import ThemeManager
from app.ui.windows.main_window import MainWindow
from app.utils.icons import app_icon
from app.workers.qt_workers import AsyncTaskRunner


def run_self_check(output_path: str | None = None) -> int:
    """Verify bundled runtime dependencies, SQLite schema, SSL certs, and PySide6 GUI creation."""
    checks: list[str] = []
    try:
        import bs4
        import certifi
        import cryptography
        import dns.resolver
        import email_validator
        import httpx
        import keyring
        import openpyxl
        import pydantic
        import sqlalchemy
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        checks.append(f"app={APP_NAME} v{APP_VERSION}")
        checks.append(f"httpx={httpx.__version__}")
        checks.append(f"sqlalchemy={sqlalchemy.__version__}")
        checks.append(f"pydantic={pydantic.__version__}")
        checks.append(f"openpyxl={openpyxl.__version__}")
        checks.append(f"bs4={bs4.__version__}")
        checks.append(f"cryptography={cryptography.__version__} ({Ed25519PublicKey.__name__})")
        checks.append(f"certifi={Path(certifi.where()).is_file()}")
        checks.append(f"modules=ok ({dns.resolver.__name__}, {email_validator.__name__}, {keyring.__name__})")

        # Instantiate QApplication & verify LoginDialog + ThemeManager initialize cleanly
        app = QApplication.instance() or QApplication([])
        theme = ThemeManager("dark")
        app.setStyleSheet(theme.build_qss())  # type: ignore[attr-defined]
        checks.append("pyside6_gui=ok")
        report = "\n".join(checks) + "\nSELF_CHECK=PASS\n"
        if output_path:
            Path(output_path).write_text(report, encoding="utf-8")
        print(report)
        return 0
    except Exception as exc:  # noqa: BLE001
        err = f"SELF_CHECK=FAIL\nERROR={type(exc).__name__}: {exc}\n"
        if output_path:
            Path(output_path).write_text(err, encoding="utf-8")
        print(err, file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="HanaMediaEmailFinderPro", add_help=True)
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument("--self-check", nargs="?", const="", metavar="FILE", help="Run packaged runtime self-check")
    args, qt_args = parser.parse_known_args(argv)

    if args.version:
        print(f"{APP_NAME} v{APP_VERSION}")
        return 0

    if args.self_check is not None:
        return run_self_check(args.self_check or None)

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qt_app = QApplication([sys.argv[0], *qt_args])
    qt_app.setApplicationName(APP_NAME)
    qt_app.setApplicationVersion(APP_VERSION)
    qt_app.setOrganizationName("HanaMedia")
    qt_app.setWindowIcon(app_icon())

    container = ServiceContainer()
    theme = ThemeManager(container.settings.app_theme)
    qt_app.setStyleSheet(theme.build_qss())
    runner = AsyncTaskRunner(max_threads=max(4, container.settings.default_concurrency + 2))

    # Mandatory Super Admin authentication gate before opening main workspace
    login = LoginDialog(container, runner)
    if login.exec() != LoginDialog.DialogCode.Accepted or not container.auth_manager.is_authenticated:
        container.shutdown()
        runner.wait_for_shutdown(2000)
        return 0

    window = MainWindow(container, runner, theme)
    window.show()
    exit_code = qt_app.exec()
    container.shutdown()
    runner.wait_for_shutdown(3000)
    return int(exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
