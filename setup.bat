@echo off
setlocal enabledelayedexpansion
echo [HanaMedia Email Finder Pro] Setting up development environment...

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.12+ is not installed or not in PATH.
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv...
    python -m venv .venv || exit /b 1
)

.venv\Scripts\python.exe -m pip install --upgrade pip || exit /b 1
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt || exit /b 1
.venv\Scripts\python.exe scripts\generate_assets.py || exit /b 1

echo [OK] Setup complete. Copy .env.example to .env and configure HANAMEDIA_AUTH_API_URL.
endlocal
