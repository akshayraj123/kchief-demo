@echo off
chcp 65001 >nul
set "WD=%~dp0run_watchdog.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%WD%"
exit /b 0
