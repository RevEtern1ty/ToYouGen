@rem Install in this folder and open a separate demo without importing personal data.
@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "from core.service.environment_service import matches_release_lock; raise SystemExit(0 if matches_release_lock() else 1)"
    if not errorlevel 1 goto ready
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\install.ps1" -LegacyMode Skip -DataRoot "%USERPROFILE%\.toyougen-demo"
if errorlevel 1 goto failed

:ready
".venv\Scripts\python.exe" -m ui.demo %*
if errorlevel 1 goto failed
popd
exit /b 0

:failed
echo Check the error above. Install Python 3.14 from python.org if Python is missing.
echo For a busy port, close the previous demo or run try_toyougen.cmd --port 0
if not defined CI pause
popd
exit /b 1
