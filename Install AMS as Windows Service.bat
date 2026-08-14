@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

REM ============================================================
REM  AMS - install as a Windows Service (one-time setup)
REM  Makes AMS start automatically with Windows, run in the
REM  background all the time, and restart itself if it crashes.
REM
REM  BEFORE RUNNING THIS:
REM  1) Download NSSM from https://nssm.cc/download (get the
REM     "win64" version).
REM  2) Copy nssm.exe out of the zip into THIS SAME FOLDER
REM     (next to this .bat file).
REM  3) Right-click this .bat file and choose
REM     "Run as administrator" (required - it will refuse to
REM     run otherwise).
REM ============================================================

echo ============================================
echo   AMS Windows Service Installer
echo ============================================
echo.

REM --- Step 1: must be running as Administrator ---
net session >nul 2>&1
if not %errorlevel% == 0 (
    echo [ERROR] This must be run as Administrator.
    echo.
    echo Right-click this file and choose "Run as administrator",
    echo then try again.
    echo.
    pause
    exit /b 1
)
echo [OK] Running as Administrator.

REM --- Step 2: nssm.exe must be next to this file ---
if not exist "%~dp0nssm.exe" (
    echo [ERROR] nssm.exe not found in this folder.
    echo.
    echo Download it from https://nssm.cc/download, open the
    echo "win64" folder inside the zip, and copy nssm.exe to:
    echo   %~dp0
    echo Then run this installer again.
    echo.
    pause
    exit /b 1
)
echo [OK] Found nssm.exe.

REM --- Step 3: find a REAL Python (never the WindowsApps stub) ---
set "PYTHON_EXE="

if exist "%~dp0venv\Scripts\python.exe" (
    set "PYTHON_EXE=%~dp0venv\Scripts\python.exe"
    echo [OK] Using existing virtual environment Python.
) else (
    echo Looking for a real Python install ^(skipping Windows Store stub^)...
    for /f "usebackq delims=" %%P in (`powershell -NoProfile -Command ^
        "$candidates = @();" ^
        "py -0p 2>$null | ForEach-Object { if ($_ -match '^\s+-V:\S+\s+\S*\s+(.+\.exe)\s*$') { $candidates += $matches[1].Trim() } };" ^
        "Get-Command python -ErrorAction SilentlyContinue | ForEach-Object { $candidates += $_.Source };" ^
        "$candidates | Where-Object { $_ -and (Test-Path $_) -and ($_ -notmatch 'WindowsApps') } | Select-Object -Unique | Select-Object -First 1"`) do (
        set "PYTHON_EXE=%%P"
    )
    if not defined PYTHON_EXE (
        echo [ERROR] Could not find a real Python install.
        echo.
        echo Install Python from https://python.org/downloads
        echo ^(tick "Add python.exe to PATH" during install^), then retry.
        pause
        exit /b 1
    )
    echo [OK] Found Python: !PYTHON_EXE!

    echo.
    echo Creating local virtual environment ^(best for Windows services^)...
    "!PYTHON_EXE!" -m venv "%~dp0venv"
    if not exist "%~dp0venv\Scripts\python.exe" (
        echo [ERROR] Failed to create venv at %~dp0venv
        pause
        exit /b 1
    )
    set "PYTHON_EXE=%~dp0venv\Scripts\python.exe"
    echo [OK] Virtual environment ready.
)

REM --- Step 4: make sure required packages are installed ---
echo.
echo Installing/checking required packages...
"%PYTHON_EXE%" -m pip install -q -r "%~dp0requirements.txt"
if not %errorlevel% == 0 (
    echo [ERROR] pip install failed - check your internet connection.
    pause
    exit /b 1
)
echo [OK] Packages ready.

REM --- Step 5: prepare logs folder ---
if not exist "%~dp0logs" mkdir "%~dp0logs"

REM --- Step 6: remove any previous AMS service so this is safe to re-run ---
sc query AMS >nul 2>&1
if %errorlevel% == 0 (
    echo Existing AMS service found - removing it first...
    "%~dp0nssm.exe" stop AMS >nul 2>&1
    "%~dp0nssm.exe" remove AMS confirm >nul 2>&1
)

REM --- Step 7: install the service (simulator + server via runner script) ---
echo.
echo Installing AMS service...
REM Use a relative script name only - full paths with spaces (e.g. "ams checks")
REM get split by NSSM and Python crashes looking for module in "...\Desktop\ams".
"%~dp0nssm.exe" install AMS "%PYTHON_EXE%" ams_service_runner.py

REM --- Step 8: configure it ---
REM Strip trailing backslash so "%ROOT%" quoting does not escape the closing quote.
set "AMS_ROOT=%~dp0"
if "%AMS_ROOT:~-1%"=="\" set "AMS_ROOT=%AMS_ROOT:~0,-1%"
"%~dp0nssm.exe" set AMS AppDirectory "%AMS_ROOT%"
"%~dp0nssm.exe" set AMS AppParameters ams_service_runner.py
"%~dp0nssm.exe" set AMS Start SERVICE_DELAYED_AUTO_START
"%~dp0nssm.exe" set AMS AppExit Default Restart
"%~dp0nssm.exe" set AMS AppRestartDelay 5000
"%~dp0nssm.exe" set AMS AppStdout "%~dp0logs\stdout.log"
"%~dp0nssm.exe" set AMS AppStderr "%~dp0logs\stderr.log"
"%~dp0nssm.exe" set AMS AppStdoutCreationDisposition 4
"%~dp0nssm.exe" set AMS AppStderrCreationDisposition 4
"%~dp0nssm.exe" set AMS DisplayName "AVATEC Alarm Monitoring System"
"%~dp0nssm.exe" set AMS Description "AMS web server and Modbus polling - starts automatically with Windows."

REM --- Step 9: start it ---
echo.
echo Starting AMS service...
"%~dp0nssm.exe" start AMS
timeout /t 4 /nobreak >nul

REM --- Step 10: verify it actually started ---
"%~dp0nssm.exe" status AMS | findstr /i "SERVICE_RUNNING" >nul
if %errorlevel% == 0 (
    echo [OK] Service is running.
) else (
    echo [WARN] Service may not have started cleanly.
    echo Check logs\stdout.log and logs\stderr.log in this folder.
    echo.
    echo Common fix: if Python path was wrong before, this reinstall
    echo should have corrected it. If it still fails, send me the log files.
)

echo.
echo ============================================
echo   Done!
echo ============================================
echo AMS is now installed as a Windows service and will start
echo automatically after Windows boots ^(delayed start, ~1 min^).
echo.
echo Check it worked:
echo   1) Open a browser to http://localhost:8000
echo   2) Or open Services ^(services.msc^) and look for "AMS"
echo.
echo Python used by the service:
echo   %PYTHON_EXE%
echo.
echo If something looks wrong, check the log files in:
echo   %~dp0logs\
echo.
pause
