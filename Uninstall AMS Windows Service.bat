@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   AMS Windows Service Uninstaller
echo ============================================
echo.

net session >nul 2>&1
if not %errorlevel% == 0 (
    echo [ERROR] This must be run as Administrator.
    echo Right-click this file and choose "Run as administrator".
    pause
    exit /b 1
)

if not exist "%~dp0nssm.exe" (
    echo [ERROR] nssm.exe not found in this folder - can't uninstall
    echo without it. Copy nssm.exe here first, same as install.
    pause
    exit /b 1
)

sc query AMS >nul 2>&1
if not %errorlevel% == 0 (
    echo No AMS service is currently installed - nothing to do.
    pause
    exit /b 0
)

echo Stopping and removing the AMS service...
"%~dp0nssm.exe" stop AMS >nul 2>&1
"%~dp0nssm.exe" remove AMS confirm

echo.
echo Done - AMS service removed. It will no longer start
echo automatically with Windows.
echo.
pause
