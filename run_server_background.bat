@echo off
chcp 65001 >nul
setlocal
set "BASE=%~dp0"
set "BASE=%BASE:~0,-1%"
set "LOG=%BASE%\logs\background_server.log"
set "OLDLOG=%BASE%\logs\background_server-old.log"

if not exist "%BASE%\logs" mkdir "%BASE%\logs"

if exist "%LOG%" (
    for %%A in ("%LOG%") do (
        if %%~zA GTR 10485760 (
            if exist "%OLDLOG%" del "%OLDLOG%"
            move "%LOG%" "%OLDLOG%" >nul
        )
    )
)

echo. >> "%LOG%"
echo ===================================================== >> "%LOG%"
echo [START BGSRV] %date% %time% >> "%LOG%"
echo ===================================================== >> "%LOG%"

set "PY=%BASE%\dist\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%BASE%\venv\Scripts\python.exe"
if not exist "%PY%" set "PY=%BASE%\.venv\Scripts\python.exe"
if not exist "%PY%" (
    for /f "delims=" %%W in ('where.exe python 2^>nul') do ( set "PY=%%W" & goto :py_done )
)
:py_done
echo FINAL PY: %PY% >> "%LOG%"
"%PY%" --version >> "%LOG%" 2>&1
echo PYRC=%ERRORLEVEL% >> "%LOG%"

cd /d "%BASE%\app"

echo LAUNCH uvicorn main:app 127.0.0.1:8000 >> "%LOG%"
"%PY%" -m uvicorn main:app --host 127.0.0.1 --port 8000 >> "%LOG%" 2>&1
set "RC=%ERRORLEVEL%"

echo ===================================================== >> "%LOG%"
echo [STOP BGSRV] RC=%RC% %date% %time% >> "%LOG%"
echo ===================================================== >> "%LOG%"

exit /b %RC%
