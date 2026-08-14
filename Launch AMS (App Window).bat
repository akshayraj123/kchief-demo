@echo off
REM ============================================================
REM  AMS one-click launcher - APP WINDOW (no browser)
REM  Double-click this file to start everything and open the
REM  dashboard in its own native app window (WebView2) - no
REM  browser tab, no address bar. Close that window to stop
REM  everything automatically.
REM ============================================================
setlocal
cd /d "%~dp0"

if exist venv\Scripts\activate.bat (
    call venv\Scripts\activate.bat
)

python -c "import webview" 2>nul
if errorlevel 1 (
    echo pywebview is not installed yet - installing dependencies...
    pip install -r requirements.txt
)

echo Starting AMS in app window...
REM pythonw = no console window pops up. All startup logging goes to
REM ams_launcher.log in this folder if you need to check what happened.
start "" pythonw "%~dp0desktop_app.py"

exit
