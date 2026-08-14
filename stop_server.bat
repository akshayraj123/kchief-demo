@echo off
chcp 65001 >nul
setlocal
echo Killing any AMS python processes...
for /f "tokens=2" %%P in ('tasklist /FI "IMAGENAME eq python.exe" /FO LIST ^| find "PID:"') do (
    echo   Kill PID %%P
    taskkill /F /PID %%P >nul 2>&1
)
echo.
echo Checking ports 8000/5020:
netstat -ano | findstr ":8000 :5020" | findstr LISTENING
if errorlevel 1 (
    echo   (none listening - server stopped)
) else (
    echo   (stale listeners above - may need to wait 10s for TCP close)
)
echo.
pause
