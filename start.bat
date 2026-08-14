@echo off
chcp 65001 >nul
title K-Chief AMS Server
cd /d "%~dp0"
echo [1/3] Checking Python...
where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: python.exe not found in PATH. Install Python 3.10+ and add to PATH, then re-run.
    pause
    exit /b 1
)
echo [2/3] Starting AMS web server...
start "AMS Browser" cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:8000/index.html"
echo [3/3] Server running — http://127.0.0.1:8000  (press Ctrl+C to stop)
echo.
cd app
python -m uvicorn main:app --host 127.0.0.1 --port 8000
pause
