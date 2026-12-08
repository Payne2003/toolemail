# Installation, Build & Upgrade Guide — HanaMedia Email Finder Pro

## 1. Installing on Windows 10/11 (64-bit)

### Option A: Windows Installer (Recommended)
1. Download `HanaMedia-Email-Finder-Pro-v1.0.0-Setup-x64.exe` and `SHA256SUMS.txt` from the private GitHub Release.
2. Verify integrity in PowerShell:
   ```powershell
   Get-FileHash .\HanaMedia-Email-Finder-Pro-v1.0.0-Setup-x64.exe -Algorithm SHA256
   ```
3. Run the installer, select your installation directory (default `%LOCALAPPDATA%\Programs\HanaMedia\EmailFinderPro`), and optionally enable the Desktop Shortcut.
4. Launch **HanaMedia Email Finder Pro** from Start Menu or Desktop.

### Option B: Portable Executable
1. Download `HanaMedia-Email-Finder-Pro-v1.0.0-Portable-x64.exe` and verify its SHA-256 hash against `SHA256SUMS.txt`.
2. Run directly on Windows 10/11 x64 — no Python installation required.

### Upgrading & Data Preservation
- Local databases, logs, and default exports are stored in `%LOCALAPPDATA%\HanaMedia\EmailFinderPro\`.
- Running a newer installer upgrades application binaries while preserving all user data and Windows Credential Locker entries.

## 2. Building From Source (Windows 10/11 x64)

### Prerequisites
- Python 3.12 (64-bit)
- Git
- Inno Setup 6 (`C:\Program Files (x86)\Inno Setup 6\ISCC.exe`)

### Automated Build
```bat
git clone https://github.com/Payne2003/hanamedia-email-finder-pro.git
cd hanamedia-email-finder-pro
build.bat
```
`build.bat` automatically:
1. Verifies environment and creates `.venv`
2. Installs locked dependencies (`requirements-dev.txt`)
3. Generates brand icons (`assets/icons/hanamedia.ico`)
4. Runs `ruff check` and `bandit -r app -lll`
5. Runs `pytest` (aborts build if any test fails)
6. Builds both Portable EXE and Onedir bundle via PyInstaller (`HanaMediaEmailFinder.spec`)
7. Builds the Inno Setup 6 installer (`installer/HanaMediaEmailFinder.iss`)
8. Smoke-tests the packaged EXEs via `--self-check`
9. Generates `USER_GUIDE.pdf`, `SHA256SUMS.txt`, and `BUILD_REPORT.md` in `release\`

## 3. Creating a New Release Version
1. Update `APP_VERSION` in `app/__init__.py`, `pyproject.toml`, `HanaMediaEmailFinder.spec`, and `CHANGELOG.md`.
2. Commit and push to `main` (verifying `ci.yml` passes on both Ubuntu and Windows).
3. Tag and push:
   ```bash
   git tag -a v1.0.1 -m "Release v1.0.1"
   git push origin v1.0.1
   ```
4. GitHub Actions (`release-windows.yml`) automatically runs tests, builds Portable & Setup EXEs, runs `--self-check`, computes SHA-256 checksums, and publishes the GitHub Release.
