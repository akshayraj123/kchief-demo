@echo off
REM ============================================================
REM  AMS one-click launcher (Windows)
REM  Double-click this file to start everything and open the
REM  dashboard in your browser. Leave the two minimized windows
REM  running in the background - closing them stops the system.
REM ============================================================
setlocal
cd /d "%~dp0"

if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
)

echo Starting Modbus simulator...
start "AMS - Modbus Simulator" /min cmd /k "python app\modbus_simulator.py"

timeout /t 2 /nobreak >nul

echo Starting web server...
start "AMS - Web Server" /min cmd /k "cd app && python -m uvicorn main:app --host 0.0.0.0 --port 8000"

timeout /t 3 /nobreak >nul

echo Opening dashboard...
start "" "http://localhost:8000"

exit
