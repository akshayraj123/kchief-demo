============================================================
  AVATEC K-Chief AMS — Windows Service Installation Guide
============================================================

Service Name:    "AVATEC K-Chief AMS"
Service Type:    Automatic (Delayed Start) — starts ~2 min after boot
Crash Recovery:  Restart the service after 30 seconds
                 Reset failure count after 1 day (86400 seconds)
                 3 consecutive restarts on failure (then nssm default)

----------------------------------------------------------------
QUICK SETUP — 5 steps
----------------------------------------------------------------

1. DOWNLOAD NSSM (Non-Sucking Service Manager)
     Go to:  https://nssm.cc/release
     Download the latest 64-bit ZIP release (e.g. nssm-2.24.zip)
     — If that site is down, try the mirror on GitHub.

2. EXTRACT nssm.exe INTO THIS FOLDER
     Open the ZIP, go into the "win64\" subfolder.
     Copy nssm.exe next to this README file:
       c:\...\kchief-demo\nssm.exe
     (Or you can put nssm.exe anywhere in your system %PATH%.)

3. RUN THE INSTALLER AS ADMINISTRATOR
     Right-click on:  install_service.bat
     Choose:          Run as administrator
     Click through the UAC prompt if asked.
     Press a key when it shows the warning banner.
     Wait for "[6/6] Done!" message.
     — If it says "Failed to install service", you are NOT admin.

4. START THE SERVICE
     Option A (GUI):  Press Win+R → type:  services.msc  → Enter
                      Find "AVATEC K-Chief AMS" in the list
                      Right-click → Start
     Option B (CMD):  Open an admin CMD and run:
                        net start "AVATEC K-Chief AMS"

5. OPEN THE WEB UI
     Launch a browser and go to:
       http://127.0.0.1:8000/index.html

Done! The service will now auto-start every time you boot Windows.

----------------------------------------------------------------
UNINSTALLING THE SERVICE
----------------------------------------------------------------

1. Right-click uninstall_service.bat → Run as administrator
2. Press a key — the script stops then removes the service.
3. Verify:  services.msc  → "AVATEC K-Chief AMS" should be gone.

----------------------------------------------------------------
START / STOP WITHOUT INSTALLING AS A SERVICE
----------------------------------------------------------------

For testing or one-off use, just double-click:
  start.bat        (simple cmd/batch launcher — most users)
  start.ps1        (PowerShell launcher — better .venv detection)

Both will open your browser automatically after the server boots.

----------------------------------------------------------------
FILES IN THIS FOLDER
----------------------------------------------------------------

  start.bat              Simple one-click launcher (CMD / batch)
  start.ps1              PowerShell launcher (auto-detects .venv)
  install_service.bat    Installs AMS as a Windows Service (needs nssm)
  uninstall_service.bat  Removes the service (needs nssm)
  service_wrapper.bat    Called BY nssm — starts uvicorn, writes logs
  README_SERVICE.txt     This file

----------------------------------------------------------------
LOG FILES — logs\ FOLDER
----------------------------------------------------------------

All logs go into the logs\ folder (auto-created):

  logs\service.log        Combined stdout/stderr from uvicorn
                          Rotated when it hits ~10 MB (saved to service-old.log)
  logs\nssm-stdout.log    NSSM service stdout (rarely used)
  logs\nssm-stderr.log    NSSM service stderr (rarely used)

If the service won't stay running, check service.log FIRST — it will
show Python import errors, missing packages, port conflicts, etc.

----------------------------------------------------------------
SERVICE CONFIGURATION DETAILS
----------------------------------------------------------------

Startup type:        Automatic (Delayed Start)
                     — Avoids boot-time resource contention.
                     — Typically starts 1–2 minutes after login prompt.

Failure recovery:    Restart the service after 30 000 ms (30 seconds)
                     Reset fail-count after 86 400 seconds (1 day)
                     Actions: Restart / Restart / Restart (3 times)
                     (After 3 crashes within 1 day, Windows stops trying.)

App exit handling:   nssm "AppExit Default" = Restart
                     — Any non-zero exit triggers an immediate restart
                       after a 30 s throttle.

Log rotation:        Enabled. Rotate daily OR at 10 MB, whichever comes first.

----------------------------------------------------------------
FIREWALL NOTE — REMOTE ACCESS
----------------------------------------------------------------

By default the server binds ONLY to 127.0.0.1 (localhost), so no one
else on the network can reach it — no firewall rule needed.

If you DO want remote access (other PCs on the LAN can open the UI):
  1. Edit service_wrapper.bat and/or start.bat
     Change:   --host 127.0.0.1
     To:       --host 0.0.0.0
  2. Re-install the service (uninstall then install again)
     OR just restart the process if using start.bat.
  3. Open Windows Firewall with Advanced Security → Inbound Rules
     → New Rule → Port → TCP port 8000 → Allow the connection
     → Check ONLY "Private" (NOT Public!) → name it "K-Chief AMS 8000".

WARNING: Only enable this on trusted networks. K-Chief AMS has no
built-in authentication — anyone on the LAN can view/edit alarms.

----------------------------------------------------------------
QUICK TROUBLESHOOTING
----------------------------------------------------------------

Symptom:   install_service.bat says "ERROR: Failed to install service."
Fix:       You did not "Run as administrator". Right-click properly.

Symptom:   Service starts then immediately stops (shows "Running" for 1 s).
Fix:       Open logs\service.log. 99% of the time it is:
             a) uvicorn/fastapi not installed — run:  pip install -r requirements.txt
             b) Port 8000 already in use — close the other app
             c) Python not in PATH when running as SYSTEM account
                → Use a .venv in the project folder (auto-detected)

Symptom:   Browser shows "This site can't be reached" on localhost:8000.
Fix:       Check that the service status is "Running" in services.msc,
           then check logs\service.log for Python tracebacks.

Symptom:   Works with start.bat but NOT as a service.
Fix:       start.bat runs as YOU; the service runs as LOCAL SYSTEM.
           Use a project-local .venv folder (install_service.bat auto-detects
           it and sets PYTHON_EXE env var). Or hardcode the full python
           path in service_wrapper.bat line with 'set "PY=..."'.
