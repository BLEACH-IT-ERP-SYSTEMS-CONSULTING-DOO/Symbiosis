@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
if exist "runtime\python\python.exe" (
    "runtime\python\python.exe" -m symbiosis --portable %*
) else (
    python -m symbiosis %*
)
if errorlevel 1 pause
