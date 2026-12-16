@rem Open the development launcher from the Windows command prompt.
@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_toyougen.ps1" %*
exit /b %errorlevel%
