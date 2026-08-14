@echo off
chcp 65001 >nul

cd /d "%~dp0"

if not exist logs mkdir logs

set "LOGFILE=%~dp0logs\service.log"
set "OLDLOG=%~dp0logs\service-old.log"

if exist "%LOGFILE%" (
    for %%A in ("%LOGFILE%") do (
        if %%~zA GTR 10485760 (
            if exist "%OLDLOG%" del "%OLDLOG%"
            move "%LOGFILE%" "%OLDLOG%" >nul
        )
    )
)

echo. >> "%LOGFILE%"
echo ===================================================== >> "%LOGFILE%"
echo [START] %date% %time% >> "%LOGFILE%"
echo ===================================================== >> "%LOGFILE%"

set "PY="
set "BASE=%~dp0"
set "BASE=%BASE:~0,-1%"

goto resolve_py

:try_candidate
set "CAND=%~1"
set "TAG=%~2"
if not exist "%CAND%" (
    echo [PY] %TAG% MISSING: %CAND% >> "%LOGFILE%"
    exit /b 1
)
"%CAND%" --version >> "%LOGFILE%" 2>&1
set "TRY_RC=%ERRORLEVEL%"
if %TRY_RC% NEQ 0 (
    echo [PY] %TAG% EXISTS BUT RUN FAILED RC=%TRY_RC%: %CAND% >> "%LOGFILE%"
    exit /b 1
)
set "PY=%CAND%"
echo [PY] %TAG% VERIFIED OK RC=0: %CAND% >> "%LOGFILE%"
exit /b 0

:resolve_py

call :try_candidate "%BASE%\dist\venv\Scripts\python.exe" "step1 dist-venv"
if %ERRORLEVEL% EQU 0 goto done_py

call :try_candidate "%BASE%\venv\Scripts\python.exe" "step2 plain-venv"
if %ERRORLEVEL% EQU 0 goto done_py

call :try_candidate "%BASE%\.venv\Scripts\python.exe" "step3 dot-venv"
if %ERRORLEVEL% EQU 0 goto done_py

call :try_candidate "%BASE%\then\venv\Scripts\python.exe" "step4 then-venv"
if %ERRORLEVEL% EQU 0 goto done_py

where.exe python >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    for /f "delims=" %%W in ('where.exe python 2^>nul') do (
        call :try_candidate "%%W" "step5 PATH"
        if %ERRORLEVEL% EQU 0 goto done_py
    )
)

if defined PYTHON_EXE (
    call :try_candidate "%PYTHON_EXE%" "step6 PYTHON_EXE"
    if %ERRORLEVEL% EQU 0 goto done_py
)

call :try_candidate "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "step7 Py313-user"
if %ERRORLEVEL% EQU 0 goto done_py

call :try_candidate "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "step8 Py312-user"
if %ERRORLEVEL% EQU 0 goto done_py

call :try_candidate "C:\Program Files\Python313\python.exe" "step9 Py313-global"
if %ERRORLEVEL% EQU 0 goto done_py

set "PY=python.exe"
echo [PY] step10 FINAL bare-fallback: python.exe >> "%LOGFILE%"

:done_py
echo FINAL PY path: %PY% >> "%LOGFILE%"

"%PY%" --version >> "%LOGFILE%" 2>&1
set "VER_RC=%ERRORLEVEL%"
echo PY version re-check RC=%VER_RC% >> "%LOGFILE%"

if %VER_RC% NEQ 0 (
    echo FATAL NO WORKING PYTHON FOUND LAST RC=%VER_RC% >> "%LOGFILE%"
    echo SOLUTIONS: >> "%LOGFILE%"
    echo   1. Run install_service.bat as ADMIN to refresh env >> "%LOGFILE%"
    echo   2. Copy project venv next to this bat as .venv or venv >> "%LOGFILE%"
    echo   3. Install Python for ALL users (C:\Program Files\Python313) >> "%LOGFILE%"
    echo ===================================================== >> "%LOGFILE%"
    echo [STOP] RC=%VER_RC% %date% %time% >> "%LOGFILE%"
    echo ===================================================== >> "%LOGFILE%"
    exit /b %VER_RC%
)

echo PY check OK >> "%LOGFILE%"
echo CD to app dir >> "%LOGFILE%"

cd "%BASE%\app"

echo START uvicorn main:app host 127.0.0.1 port 8000 >> "%LOGFILE%"
"%PY%" -m uvicorn main:app --host 127.0.0.1 --port 8000 >> "%LOGFILE%" 2>&1

set EXITCODE=%ERRORLEVEL%

echo ===================================================== >> "%LOGFILE%"
echo [STOP] RC=%EXITCODE% %date% %time% >> "%LOGFILE%"
echo ===================================================== >> "%LOGFILE%"

exit /b %EXITCODE%
