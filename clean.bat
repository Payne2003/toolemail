@echo off
echo Cleaning build, dist, caches, and temporary release outputs...
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
rmdir /s /q .pytest_cache 2>nul
rmdir /s /q .ruff_cache 2>nul
for /d /r %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d"
echo [OK] Clean complete.
