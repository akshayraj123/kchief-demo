@echo off
chcp 65001 >nul
echo ================================================================
echo   WARNING: THIS SCRIPT REQUIRES nssm.exe
echo ================================================================
echo.
echo   You MUST download NSSM (Non-Sucking Service Manager) first:
echo.
echo     1. Go to https://nssm.cc/release
echo     2. Download the latest 64-bit release (nssm-2.24.zip or newer)
echo     3. Extract nssm.exe from the win64/ folder
echo     4. Place nssm.exe in the SAME folder as this .bat file:
echo        "%~dp0"
echo     5. OR: put nssm.exe somewhere in your system PATH
echo.
echo   Then RIGHT-CLICK this .bat and choose "Run as administrator"
echo.
echo ================================================================
echo.
pause

cd /d "%~dp0"

where nssm >nul 2>nul
if errorlevel 1 (
    if exist "%~dp0nssm.exe" (
        set "NSSM=%~dp0nssm.exe"
    ) else (
        echo ERROR: nssm.exe not found. Place it next to this .bat or add to PATH.
        pause
        exit /b 1
    )
) else (
    for /f "delims=" %%i in ('where nssm') do set "NSSM=%%i"
)

echo [1/6] nssm found at: %NSSM%

set "SERVICE_NAME=AVATEC K-Chief AMS"
set "WRAPPER=%~dp0service_wrapper.bat"

if exist "%~dp0.venv\Scripts\python.exe" (
    echo [2/6] Found .venv — will use virtualenv python in wrapper
    set "PYTHON=%~dp0.venv\Scripts\python.exe"
) else (
    echo [2/6] No .venv found — will use global python in wrapper
    set "PYTHON=python.exe"
)

echo [3/6] Ensuring logs folder exists...
if not exist "%~dp0logs" mkdir "%~dp0logs"

echo [4/6] Installing service "%SERVICE_NAME%"...
"%NSSM%" install "%SERVICE_NAME%" "%WRAPPER%" >nul 2>&1
if errorlevel 1 (
    echo ERROR: Failed to install service. Are you running as Administrator?
    pause
    exit /b 1
)

"%NSSM%" set "%SERVICE_NAME%" AppDirectory "%~dp0" >nul
"%NSSM%" set "%SERVICE_NAME%" DisplayName "AVATEC K-Chief AMS" >nul
"%NSSM%" set "%SERVICE_NAME%" Description "K-Chief Alarm Management System web server (uvicorn + FastAPI)" >nul
"%NSSM%" set "%SERVICE_NAME%" Start SERVICE_DELAYED_AUTO_START >nul
"%NSSM%" set "%SERVICE_NAME%" AppStdout "%~dp0logs\nssm-stdout.log" >nul
"%NSSM%" set "%SERVICE_NAME%" AppStderr "%~dp0logs\nssm-stderr.log" >nul
"%NSSM%" set "%SERVICE_NAME%" AppRotateFiles 1 >nul
"%NSSM%" set "%SERVICE_NAME%" AppRotateSeconds 86400 >nul
"%NSSM%" set "%SERVICE_NAME%" AppRotateBytes 10485760 >nul
"%NSSM%" set "%SERVICE_NAME%" AppRestartDelay 30000 >nul
"%NSSM%" set "%SERVICE_NAME%" AppThrottle 30000 >nul
"%NSSM%" set "%SERVICE_NAME%" AppExit Default Restart >nul

"%NSSM%" set "%SERVICE_NAME%" AppEnvironmentExtra "PYTHON_EXE=%PYTHON%" "PROJECT_ROOT=%~dp0" >nul

echo [5/6] Service installed. Configuring failure recovery...
sc failure "%SERVICE_NAME%" reset= 86400 actions= restart/30000/restart/30000/restart/30000 >nul
sc failureflag "%SERVICE_NAME%" 1 >nul

echo [6/6] Done!
echo.
echo Service "%SERVICE_NAME%" installed successfully.
echo To start it now, run: net start "%SERVICE_NAME%"
echo Or open services.msc, find it, and click Start.
echo Then browse to: http://127.0.0.1:8000
echo.
pause
