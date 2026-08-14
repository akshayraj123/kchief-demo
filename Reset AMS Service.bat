@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   AMS Service - Full Reset
echo ============================================
echo.

net session >nul 2>&1
if not %errorlevel% == 0 (
    echo [ERROR] Right-click this file and choose "Run as administrator".
    pause
    exit /b 1
)

if not exist "%~dp0nssm.exe" (
    echo [ERROR] nssm.exe not found in this folder.
    pause
    exit /b 1
)

set "AMS_ROOT=%~dp0"
if "%AMS_ROOT:~-1%"=="\" set "AMS_ROOT=%AMS_ROOT:~0,-1%"

echo [1/6] Stopping AMS service...
"%~dp0nssm.exe" stop AMS >nul 2>&1
timeout /t 3 /nobreak >nul

echo [2/6] Freeing port 8000 ^(leftover crash processes^)...
powershell -NoProfile -Command ^
  "Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"

echo [3/6] Fixing service paths...
"%~dp0nssm.exe" set AMS AppDirectory "%AMS_ROOT%"
"%~dp0nssm.exe" set AMS AppParameters ams_service_runner.py
"%~dp0nssm.exe" set AMS AppThrottle 0

echo [4/6] Unpausing service...
"%~dp0nssm.exe" continue AMS >nul 2>&1
sc continue AMS >nul 2>&1

echo [5/6] Clearing old error log...
if exist "%~dp0logs\stderr.log" del /f /q "%~dp0logs\stderr.log"
if exist "%~dp0logs\stdout.log" del /f /q "%~dp0logs\stdout.log"

echo [6/6] Starting AMS service...
"%~dp0nssm.exe" start AMS
timeout /t 8 /nobreak >nul

"%~dp0nssm.exe" status AMS | findstr /i "SERVICE_RUNNING" >nul
if %errorlevel% == 0 (
    echo.
    echo [OK] Service is RUNNING.
    echo Open http://localhost:8000 in your browser.
) else (
    echo.
    echo Status:
    "%~dp0nssm.exe" status AMS
    echo.
    echo If still stuck, send me logs\stderr.log
)

echo.
pause
