@echo off
setlocal enabledelayedexpansion
set APP_VERSION=1.1.0

echo ====================================================================
echo  HanaMedia Email Finder Pro v%APP_VERSION% - Automated Windows Build
echo ====================================================================

echo [1/11] Checking environment...
where python >nul 2>&1 || (echo [ERROR] Python not found & exit /b 1)

echo [2/11] Ensuring virtual environment...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || exit /b 1
)

echo [3/11] Installing locked dependencies...
.venv\Scripts\python.exe -m pip install --upgrade pip || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt || exit /b 1
.venv\Scripts\python.exe scripts\generate_assets.py || exit /b 1

echo [4/11] Running Ruff lint & Bandit security scan...
.venv\Scripts\ruff.exe check app tests scripts || exit /b 1
.venv\Scripts\bandit.exe -r app -lll || exit /b 1

echo [5/11] Running full test suite...
set QT_QPA_PLATFORM=offscreen
.venv\Scripts\pytest.exe -v
if errorlevel 1 (
    echo [6/11] Mandatory tests failed! Aborting build.
    exit /b 1
)

if not exist "release" mkdir release

echo [7/11] Building Portable x64 EXE and Installer Folder with PyInstaller...
set HANAMEDIA_BUILD_MODE=onefile
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean HanaMediaEmailFinder.spec || exit /b 1
copy /y "dist\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Portable-x64.exe" "release\" || exit /b 1

set HANAMEDIA_BUILD_MODE=onedir
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean HanaMediaEmailFinder.spec || exit /b 1

echo [8/11] Building Windows Installer with Inno Setup...
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (
    echo [ERROR] Inno Setup 6 ISCC.exe not found at %ISCC%
    exit /b 1
)
%ISCC% /DAppVersion=%APP_VERSION% installer\HanaMediaEmailFinder.iss || exit /b 1

echo [9/11] Verifying outputs and running EXE smoke self-check...
if not exist "release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Portable-x64.exe" exit /b 1
if not exist "release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Setup-x64.exe" exit /b 1
"release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Portable-x64.exe" --self-check release\smoke_portable.txt || exit /b 1
"dist\HanaMediaEmailFinderPro\HanaMediaEmailFinderPro.exe" --self-check release\smoke_onedir.txt || exit /b 1

echo [10/11] Generating USER_GUIDE.pdf and SHA256SUMS.txt...
.venv\Scripts\python.exe scripts\generate_user_guide_pdf.py release\USER_GUIDE.pdf || exit /b 1
.venv\Scripts\python.exe scripts\generate_checksums.py release\SHA256SUMS.txt ^
    "release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Portable-x64.exe" ^
    "release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Setup-x64.exe" ^
    "release\USER_GUIDE.pdf" || exit /b 1

echo [11/11] Generating BUILD_REPORT.md...
.venv\Scripts\python.exe scripts\generate_build_report.py release\BUILD_REPORT.md ^
    "release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Portable-x64.exe" ^
    "release\HanaMedia-Email-Finder-Pro-v%APP_VERSION%-Setup-x64.exe" ^
    "release\USER_GUIDE.pdf" || exit /b 1

echo [SUCCESS] Build complete. Artifacts located in release\
endlocal
