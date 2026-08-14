"""
Headless AMS server entrypoint for PyInstaller bundling.

KEY: We import main BEFORE uvicorn.run() and pass main.app directly.
This forces PyInstaller's static analysis to walk the FULL import graph:
main -> database, alarm_engine, modbus_client, sim_server,
      -> fastapi, starlette, pydantic, pymodbus, jwt, passlib, bcrypt, etc.
"""
import os
import sys
from pathlib import Path


def resolve_project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


PROJECT_ROOT = resolve_project_root()
APP_DIR = PROJECT_ROOT / "app"

if not APP_DIR.is_dir():
    sys.stderr.write(
        f"[FATAL] app folder not found at: {APP_DIR}\n"
        f"        Place AMS-SERVER.exe in the project root folder\n"
        f"        next to app/, static/, config/, logs/ directories.\n"
    )
    sys.exit(2)

os.chdir(APP_DIR)
sys.path.insert(0, str(APP_DIR))

import main  # noqa: E402  -- forces PyInstaller to collect all app deps

import uvicorn  # noqa: E402


def run() -> None:
    uvicorn.run(
        main.app,
        host="127.0.0.1",
        port=8000,
        log_level="info",
    )


if __name__ == "__main__":
    run()
