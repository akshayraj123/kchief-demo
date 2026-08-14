@echo off
chcp 65001 >nul
setlocal

set "BASE=%~dp0"
set "BASE=%BASE:~0,-1%"
set "TASK_LOGON=AVATEC-AMS-AUTOSTART"
set "TASK_WATCH=AVATEC-AMS-WATCHDOG"
set "LAUNCHER=%BASE%\run_server_background.bat"
set "WATCHDOG=%BASE%\run_watchdog.ps1"

echo ========================================================
echo   AVATEC K-Chief AMS - Task Scheduler Autostart Setup
echo ========================================================
echo.
echo   Launcher: %LAUNCHER%
echo.

where.exe schtasks >nul 2>nul
if errorlevel 1 (
    echo ERROR: schtasks.exe not found. Are you on a supported Windows version?
    pause
    exit /b 1
)

if not exist "%LAUNCHER%" (
    echo ERROR: run_server_background.bat missing. Expected at: %LAUNCHER%
    pause
    exit /b 1
)

if not exist "%WATCHDOG%" (
    echo ERROR: run_watchdog.ps1 missing. Expected at: %WATCHDOG%
    pause
    exit /b 1
)

echo [1/5] Removing old tasks (if any)...
schtasks /Delete /TN "%TASK_LOGON%" /F >nul 2>&1
schtasks /Delete /TN "%TASK_WATCH%" /F >nul 2>&1
timeout /t 1 /nobreak >nul

echo [2/5] Registering ONLOGON auto-start task (runs as YOU)...
schtasks /Create /TN "%TASK_LOGON%" /F ^
  /TR "\"cmd.exe\" /c start \"\" /min \"%LAUNCHER%\"" ^
  /SC ONLOGON ^
  /RL HIGHEST ^
  /DELAY 0000:30

if errorlevel 1 (
    echo FAIL: Could not create ONLOGON task. Try running this batch file AS ADMINISTRATOR.
    pause
    exit /b 2
)
echo        OK.

echo [3/5] Registering 5-minute watchdog task (crash recovery)...
schtasks /Create /TN "%TASK_WATCH%" /F ^
  /TR "\"powershell.exe\" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%WATCHDOG%\"" ^
  /SC MINUTE /MO 5 ^
  /RL HIGHEST

if errorlevel 1 (
    echo FAIL: Could not create WATCHDOG task. Try running AS ADMINISTRATOR.
    pause
    exit /b 3
)
echo        OK.

echo [4/5] Running ONLOGON task NOW so server is up immediately...
schtasks /Run /TN "%TASK_LOGON%" >nul 2>&1
echo        Triggered.

echo [5/5] Running watchdog ONCE NOW to make sure it starts...
schtasks /Run /TN "%TASK_WATCH%" >nul 2>&1
echo        Triggered.

echo.
echo ========================================================
echo   DONE!
echo ========================================================
echo.
echo   - Auto-starts when YOU log in (ONLOGON, 30s delay)
echo   - Crash-recovery: every 5 minutes if :8000 not answering
echo   - Runs as YOUR account (accesses your Store Python correctly)
echo.
echo   Wait 15 seconds, then open: http://127.0.0.1:8000/
echo.
pause
