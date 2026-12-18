@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
set "legacy="
if exist "Symbiosis.exe" set "legacy=--portable"
if exist "runtime\python\python.exe" (
    "runtime\python\python.exe" -m symbiosis %legacy% %*
) else (
    python -m symbiosis %*
)
if errorlevel 1 pause
