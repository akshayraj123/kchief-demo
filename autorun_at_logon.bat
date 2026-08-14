@echo off
chcp 65001 >nul
set "L=%~dp0run_server_background.bat"
start "" /min "%L%"
exit /b 0
