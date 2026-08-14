@echo off
REM Quick repair: fixes the broken WindowsApps python.exe path and
REM re-points the service at the local venv + service runner script.
REM Right-click -> Run as administrator.

cd /d "%~dp0"
call "%~dp0Install AMS as Windows Service.bat"
