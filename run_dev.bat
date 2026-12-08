@echo off
setlocal
if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found. Running setup.bat first...
    call setup.bat || exit /b 1
)
.venv\Scripts\python.exe -m app.main %*
endlocal
