@echo off
chcp 65001 >nul
setlocal
set "TASK_LOGON=AVATEC-AMS-AUTOSTART"
set "TASK_WATCH=AVATEC-AMS-WATCHDOG"

echo ========================================================
echo   AVATEC K-Chief AMS - Remove Autostart Tasks
echo ========================================================
echo.
echo [1/2] Removing ONLOGON auto-start task...
schtasks /Delete /TN "%TASK_LOGON%" /F
echo.
echo [2/2] Removing watchdog task...
schtasks /Delete /TN "%TASK_WATCH%" /F
echo.
echo Done. If you want to kill the currently-running AMS server,
echo open Task Manager -^> Details -^> find python.exe -^> End Task,
echo or run stop_server.bat.
echo.
pause
