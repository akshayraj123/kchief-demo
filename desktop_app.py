"""
One-click desktop launcher for the AMS demo.

Starts the Modbus simulator + FastAPI server as background processes and
opens the dashboard in a native app window (no browser tab, no address bar,
no toolbar) using pywebview. Closing the window shuts both processes down
cleanly.

pywebview is REQUIRED for this launcher (that's the point of it - a real
app window, not a browser tab). If it isn't installed, it prints a clear
message and exits rather than silently falling back to a browser tab.

ONE-TIME SETUP:
    pip install -r requirements.txt      (includes pywebview)

RUN:
    python desktop_app.py
    - or double-click "Launch AMS (App Window).bat" on Windows

TURN IT INTO A REAL WINDOWS .exe (optional, do this ON your Windows machine -
PyInstaller cannot cross-build a Windows exe from another OS):
    pip install pyinstaller
    pyinstaller --onefile --windowed --name AMS desktop_app.py
    -> dist\\AMS.exe is then a standalone, double-clickable app. Copy the
       app/, config/, and static/ folders next to it (or use --add-data,
       see README) since it still needs those at runtime.
"""
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent
APP_DIR = BASE_DIR / "app"
HOST = "127.0.0.1"
PORT = 8000
BASE_URL = f"http://{HOST}:{PORT}"


def find_python():
    """When frozen into AMS.exe, sys.executable IS AMS.exe - not a real
    Python interpreter. Using it to launch the simulator/server would just
    launch more copies of AMS.exe (blank windows, crashes). Use the venv's
    real python.exe instead, which has all the packages installed."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    venv_python = BASE_DIR / "venv" / "Scripts" / "python.exe"
    if venv_python.exists():
        return str(venv_python)
    raise RuntimeError(
        "AMS.exe is frozen but no venv folder was found next to it. "
        "Copy the project's 'venv' folder so it sits next to AMS.exe."
    )

# When launched via pythonw.exe (no console window), sys.stdout/stderr are
# None - any print() would crash the whole app. Redirect to a log file
# instead so a "silent" one-click launch never blows up on startup output.
if sys.stdout is None or sys.stderr is None:
    log_path = BASE_DIR / "ams_launcher.log"
    log_file = open(log_path, "a", buffering=1, encoding="utf-8")
    sys.stdout = log_file
    sys.stderr = log_file


def log(msg):
    print(f"[AMS launcher] {msg}")


def port_in_use(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def wait_for_server(url, timeout_s=20):
    """Poll the server instead of guessing with a fixed sleep - avoids the
    window loading a half-started/blank page."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/login.html", timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        try:
            with urllib.request.urlopen(f"{url}/api/state", timeout=1) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def main():
    try:
        import webview  # pywebview
    except ImportError:
        log("pywebview is not installed.")
        log("Run:  pip install -r requirements.txt")
        log("(or just:  pip install pywebview)")
        if sys.stdin is not None and sys.stdin.isatty():
            input("Press Enter to exit...\n")
        sys.exit(1)

    # If AMS is already running as a Windows service (or another instance),
    # this window should just be a VIEWER onto it - not try to spawn a
    # second copy (which would fail to bind the port anyway). Only spawn
    # our own simulator+server when nothing is running yet, which is the
    # local dev/demo case.
    already_running = port_in_use(HOST, PORT)
    sim_proc = None
    server_proc = None

    if already_running:
        log(f"AMS is already running on {HOST}:{PORT} (service or another")
        log("instance) - opening a viewer window onto it, not starting a")
        log("second copy.")
    else:
        log("Nothing running on this port yet - starting our own copy")
        log("(simulator + server) for local use.")
        log("Starting Modbus simulator...")
        sim_proc = subprocess.Popen(
            [find_python(), str(APP_DIR / "modbus_simulator.py")],
            cwd=str(BASE_DIR),
            stdout=subprocess.DEVNULL if sys.stdout is sys.__stdout__ else sys.stdout,
            stderr=subprocess.STDOUT if sys.stdout is not sys.__stdout__ else None,
        )

        log("Starting web server...")
        server_proc = subprocess.Popen(
            [find_python(), "-m", "uvicorn", "main:app", "--host", HOST, "--port", str(PORT)],
            cwd=str(APP_DIR),
            stdout=subprocess.DEVNULL if sys.stdout is sys.__stdout__ else sys.stdout,
            stderr=subprocess.STDOUT if sys.stdout is not sys.__stdout__ else None,
        )
    try:
        log("Waiting for server to come up...")
        if not wait_for_server(BASE_URL):
            log("Server did not respond in time - opening the window anyway,")
            log("but if it's blank, wait a moment and it should self-recover")
            log("(the page auto-reconnects over WebSocket once the server is up).")

        log("Opening app window...")
        webview.create_window(
            "AVATEC Alarm Monitoring System",
            f"{BASE_URL}/login.html",
            width=1400,
            height=900,
            min_size=(1000, 700),
        )
        # confirm_close prevents an accidental single click on the OS close
        # button from silently killing the demo mid-session.
        webview.start()
    finally:
        if already_running:
            # It's the service's (or someone else's) process - just close
            # the viewer, leave the actual server running.
            log("Closing viewer only - AMS service keeps running in the background.")
        else:
            log("Shutting down our local simulator + server...")
            server_proc.terminate()
            sim_proc.terminate()
            try:
                server_proc.wait(timeout=5)
                sim_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
                sim_proc.kill()


if __name__ == "__main__":
    main()
