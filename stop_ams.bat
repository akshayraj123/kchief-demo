@echo off
REM Stops both AMS background windows started by start_ams.bat
echo Stopping AMS...
taskkill /F /FI "WINDOWTITLE eq AMS - Modbus Simulator*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq AMS - Web Server*" >nul 2>&1
echo Done. You can close this window.
pause
