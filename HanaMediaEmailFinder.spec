# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for HanaMedia Email Finder Pro v1.0.0 (Windows x64 GUI Mode).

Builds:
  1. Single-file portable EXE: dist/HanaMedia-Email-Finder-Pro-v1.0.0-Portable-x64.exe
  2. Folder distribution (for Inno Setup installer): dist/HanaMediaEmailFinderPro/HanaMediaEmailFinderPro.exe

Security guarantees:
  - Bundles NO .env, NO secrets, NO SQLite databases, NO test fixtures.
  - Bundles certifi CA bundle for strict TLS verification.
  - Playwright Chromium browser binary is NOT bundled by default (opt-in ~150MB runtime; see INSTALLATION.md).
"""

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve()
APP_VERSION = "1.2.0"
BUILD_MODE = os.environ.get("HANAMEDIA_BUILD_MODE", "onedir").strip().lower()
ICON_PATH = ROOT / "assets" / "icons" / "hanamedia.ico"

datas = [
    (str(ROOT / "assets"), "assets"),
] + collect_data_files("certifi") + collect_data_files("email_validator")

hiddenimports = (
    [
        "PySide6.QtSvg",
        "PySide6.QtNetwork",
        "sqlalchemy.dialects.sqlite",
        "dns.resolver",
        "dns.rdtypes.ANY.MX",
        "dns.rdtypes.IN.A",
        "dns.rdtypes.IN.AAAA",
        "keyring.backends.Windows",
        "socksio",
        "lxml.etree",
        "lxml._elementpath",
        "certifi",
        "cryptography.hazmat.primitives.asymmetric.ed25519",
    ]
    + collect_submodules("app")
)

excludes = [
    "pytest",
    "pytest_qt",
    "bandit",
    "ruff",
    "unittest.mock",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore",
    "PySide6.QtQuick3D",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtMultimedia",
]

a = Analysis(
    [str(ROOT / "app" / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

if BUILD_MODE == "onefile":
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=f"HanaMedia-Email-Finder-Pro-v{APP_VERSION}-Portable-x64",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ICON_PATH) if ICON_PATH.exists() else None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="HanaMediaEmailFinderPro",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ICON_PATH) if ICON_PATH.exists() else None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="HanaMediaEmailFinderPro",
    )
