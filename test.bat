@echo off
setlocal
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Run setup.bat first.
    exit /b 1
)
echo [1/3] Running Ruff lint...
.venv\Scripts\ruff.exe check app tests scripts || exit /b 1
echo [2/3] Running Bandit static security audit...
.venv\Scripts\bandit.exe -r app -lll || exit /b 1
echo [3/3] Running pytest suite...
set QT_QPA_PLATFORM=offscreen
.venv\Scripts\pytest.exe -v || exit /b 1
echo [OK] All lint, security, and automated tests passed!
endlocal
