@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "SERVICE_NAME=AVATEC K-Chief AMS"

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

echo Uninstalling service: "%SERVICE_NAME%"
echo.
echo [1/3] Stopping service...
"%NSSM%" stop "%SERVICE_NAME%" >nul 2>&1
timeout /t 2 /nobreak >nul

echo [2/3] Removing service...
"%NSSM%" remove "%SERVICE_NAME%" confirm >nul 2>&1
if errorlevel 1 (
    echo Warning: nssm remove returned error. Trying sc delete as fallback...
    sc delete "%SERVICE_NAME%" >nul 2>&1
)

timeout /t 1 /nobreak >nul

echo [3/3] Verifying removal...
sc query "%SERVICE_NAME%" >nul 2>&1
if errorlevel 1060 (
    echo.
    echo SUCCESS: Service "%SERVICE_NAME%" has been removed.
) else (
    echo.
    echo WARNING: Service may still exist. Try running this .bat as Administrator,
    echo          or manually run: sc delete "%SERVICE_NAME%"
)
echo.
pause
