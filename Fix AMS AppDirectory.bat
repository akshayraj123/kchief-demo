@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   AMS Service - Path Fix (spaces + pause)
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

echo Fixing AppDirectory and AppParameters...
echo   ^(Your folder path has spaces - NSSM must use a relative script name.^)
"%~dp0nssm.exe" set AMS AppDirectory "%AMS_ROOT%"
"%~dp0nssm.exe" set AMS AppParameters ams_service_runner.py

echo.
echo Unpausing service if NSSM paused it after repeated crashes...
"%~dp0nssm.exe" continue AMS >nul 2>&1

echo.
echo Current settings:
"%~dp0nssm.exe" get AMS Application
"%~dp0nssm.exe" get AMS AppParameters
"%~dp0nssm.exe" get AMS AppDirectory

echo.
echo Restarting AMS service...
"%~dp0nssm.exe" stop AMS >nul 2>&1
timeout /t 2 /nobreak >nul
"%~dp0nssm.exe" start AMS
timeout /t 6 /nobreak >nul

"%~dp0nssm.exe" status AMS | findstr /i "SERVICE_RUNNING" >nul
if %errorlevel% == 0 (
    echo.
    echo [OK] Service is RUNNING.
    echo Open http://localhost:8000 in your browser to confirm.
) else (
    echo.
    echo [WARN] Service still not running.
    echo Check logs\stderr.log - send me the last few lines if stuck.
    "%~dp0nssm.exe" status AMS
)

echo.
pause
