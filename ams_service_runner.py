"""
Windows Service entry point for AMS.

Starts the Modbus simulator and the FastAPI/uvicorn server together so the
service is self-contained after reboot (no separate simulator process needed).
"""
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APP_DIR = BASE_DIR / "app"
PORT = 8000
procs: list[subprocess.Popen] = []
_win_job = None


def _port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _wait_for_port_free(port: int, timeout_s: float = 30) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if not _port_in_use(port):
            return True
        time.sleep(0.5)
    return False


def _win_setup_job():
    """Tie child processes to this process - they die when the service stops."""
    global _win_job
    if sys.platform != "win32":
        return None

    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = 0x00002000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
    _win_job = job
    return job


def _win_assign_to_job(proc: subprocess.Popen, job) -> None:
    if sys.platform != "win32" or not job or proc.poll() is not None:
        return
    import ctypes
    ctypes.windll.kernel32.AssignProcessToJobObject(job, proc._handle)


def _spawn(cmd: list[str], *, cwd: str, job) -> subprocess.Popen:
    kwargs = {"cwd": cwd}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(cmd, **kwargs)
    _win_assign_to_job(proc, job)
    return proc


def shutdown(*_args):
    for proc in procs:
        try:
            proc.terminate()
        except Exception:
            pass
    for proc in procs:
        try:
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def main():
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    job = _win_setup_job()

    if not _wait_for_port_free(PORT):
        print(f"Port {PORT} still in use after 30s - exiting so NSSM can retry later.", file=sys.stderr)
        sys.exit(1)

    sim = _spawn(
        [sys.executable, str(APP_DIR / "modbus_simulator.py")],
        cwd=str(BASE_DIR),
        job=job,
    )
    procs.append(sim)
    time.sleep(1.5)

    if not _wait_for_port_free(PORT, timeout_s=10):
        print(f"Port {PORT} became busy before server start.", file=sys.stderr)
        shutdown()
        sys.exit(1)

    server = _spawn(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", str(PORT)],
        cwd=str(APP_DIR),
        job=job,
    )
    procs.append(server)

    while True:
        for proc in procs:
            code = proc.poll()
            if code is not None:
                shutdown()
                sys.exit(code or 1)
        time.sleep(1)


if __name__ == "__main__":
    main()
