# AVATEC Alarm Monitoring System (Demo)

A multi-page example of a marine Alarm & Monitoring System (AMS) in the
spirit of Kongsberg K-Chief: a web dashboard (12 pages), a local FastAPI
server, Modbus TCP IO integration, tank/engine/safety visualizations, and an
ISA-18.2-style alarm state machine (active → acknowledged → return-to-normal).

This is a **teaching / prototyping example**, not a certified marine
product. Real AMS installations (K-Chief, etc.) go through class approval
(DNV, ABS, LR...) and redundancy requirements this demo does not attempt.

---

## 1. Installation

**Requirements:** Python 3.10+

```bash
# 1. Unzip and enter the project
cd kchief-demo

# 2. Create a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
```

### Windows: one-click start

Two one-click options are provided — pick whichever you want:

- **`Launch AMS (App Window).bat`** — recommended. Opens the dashboard in
  its own native app window (WebView2): no browser tab, no address bar, no
  tabs. Closing that window stops the simulator and server automatically.
  First run installs `pywebview` automatically if it's missing. See
  **§1b** below for details.
- **`start_ams.bat`** — opens the dashboard in your regular browser instead.
  Two small minimized windows appear in the background (the simulator and
  server logs; leave them running). To stop everything, double-click
  `stop_ams.bat`, or just close those two minimized windows.

Either way, do the one-time setup steps above first (venv + `pip install -r
requirements.txt`).

### Mac/Linux — or Windows without the .bat

```bash
chmod +x run_demo.sh
./run_demo.sh
```

Open **http://localhost:8000** in a browser. That's it — values will start
drifting, a few alarms will already be active (seeded by the simulator's
random walk), and you can navigate the 12 pages from the top nav.

If you'd rather run the two processes yourself (e.g. for debugging):

```bash
# terminal 1 — pretend IO racks (Modbus TCP slave)
python3 app/modbus_simulator.py

# terminal 2 — the web server
cd app
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 1b. Native app window (recommended)

`desktop_app.py` starts both background processes AND opens the dashboard
in a native window using Windows' built-in WebView2 engine (already on
most Windows 10/11 machines) — its own window, no address bar, no browser
tabs, nothing to alt-tab past. It waits for the server to actually be
ready before opening the window (instead of guessing with a timer), and
closing the window shuts the simulator and server down cleanly.

- **One click:** double-click `Launch AMS (App Window).bat`. It installs
  `pywebview` on first run if needed, then launches with no console window
  — if something goes wrong on startup, check `ams_launcher.log` in this
  folder.
- **From a terminal:**
  ```powershell
  pip install -r requirements.txt
  python desktop_app.py
  ```

Unlike the previous version of this launcher, `pywebview` is now a real
requirement here (it's in `requirements.txt`) rather than an optional
fallback — the whole point of this launcher is the app window, so it no
longer silently opens a browser tab if `pywebview` is missing; it tells
you what to install instead.

**To turn it into a real double-clickable `AMS.exe`** (no visible console,
no "python" anywhere in sight — do this on your Windows machine, since
PyInstaller can't cross-build a Windows exe from another OS):

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed --name AMS desktop_app.py
```

This produces `dist\AMS.exe`. Copy the `app\`, `config\`, and `static\`
folders so they sit next to `AMS.exe` (it still reads those at runtime —
this demo doesn't bundle them into the exe itself, keeping it simple and
lightweight). From then on, `AMS.exe` is a normal double-click app: no
terminal, no Python visible, just the dashboard opening in its own window.
You can pin it to the Start Menu or taskbar like any other program.

---

## 2. How it works, step by step

```
Browser (12 HTML pages)  <--WebSocket + REST-->  FastAPI server (local)  <--Modbus TCP-->  IO racks
   static/*.html               app/main.py           app/modbus_client.py    app/modbus_simulator.py (demo)
   static/common.js                                  app/alarm_engine.py     -- or real hardware --
                                                       app/database.py (SQLite)
```

1. **`config/io_points.json`** is the single source of truth for every tag:
   its Modbus register address, engineering unit/scaling, alarm limits, and
   which page/zone/tank/machine it belongs to.
2. **`app/modbus_simulator.py`** starts a Modbus TCP *slave* on `:5020` and
   randomly walks every configured point once a second (a stand-in for real
   IO hardware — see §6 to point at real equipment instead).
3. **`app/modbus_client.py`** is the Modbus TCP *master* inside the web
   server. Once a second it polls every point over Modbus, converts raw
   register values to engineering units, and hands each one to the alarm
   engine.
4. **`app/alarm_engine.py`** compares each value against its configured
   HH/H/L/LL limits (analog) or alarm state (digital) and tracks the
   alarm lifecycle: `ACTIVE_UNACK → ACTIVE_ACK` (operator acked while still
   abnormal) or `ACTIVE_UNACK → RTN_UNACK` (condition cleared before being
   acked, still needs an ack) → removed once both acked and normal. Alarm
   priority (`CRITICAL` / `WARNING` / `STATUS`) is shown to the operator as
   **High / Medium / Low** severity throughout the UI.
5. **`app/database.py`** logs every alarm transition to a local SQLite file
   (`data/alarms.db`) for the History page.
6. **`app/main.py`** ties it together: a WebSocket at `/ws` pushes the full
   live state to every connected browser tab once per poll cycle; REST
   endpoints handle acknowledge / silence / manual DO writes / history /
   diagnostics queries; and it serves the 10 static HTML pages.
7. **`static/common.js`** is shared by every page: it opens the WebSocket,
   keeps the top bar (link status, overall alarm state, clock), the red
   alarm banner, and the "Active Alarms" sidebar in sync, and provides
   shared chart/gauge/icon helpers — then hands the parsed state to
   whichever page-specific script is listening (`AMS.onState(callback)`),
   so each page only has to draw its own visualization.

---

## 3. The 12 pages

| Page | File | What it shows |
|---|---|---|
| **Active Alarms** | `index.html` | Landing page: severity summary (High/Medium/Low), bar charts of active alarms by severity and by system, and a large sortable alarm board with acknowledge controls. |
| **Machinery** | `machinery.html` | Main engine, auxiliary generators, boiler, and inert gas generator (IGG) — analog/digital I/O grouped by machine, each analog value with a threshold gauge bar. |
| **Engine Mimic** | `engine.html` | An SVG engine schematic (6 cylinders, turbocharger, flywheel, sump, cooling circuit, fuel day tank) with live parameter callouts positioned over the part of the engine they belong to, colored by alarm severity. |
| **System Overview** | `overview.html` | A ship-plan mimic diagram (Engine Room / Power / Boiler-IGG / Tank Groups) shaded by worst active-alarm severity, plus detail cards for each zone. |
| **Safety & Environment** | `safety.html` | Deck-plan pin diagram of bilge high-water sensors, fire detection zones, and watertight door status, plus detailed I/O lists per category. |
| **Cargo Tanks** | `tanks-cargo.html` | Cargo tanks (CT1–CT4) drawn as compartments inside a top-down vessel hull outline, colored by alarm severity, each showing level % and temperature. |
| **Ballast Tanks** | `tanks-ballast.html` | Fore/aft peak and port/starboard wing ballast tanks drawn as compartments inside the same vessel hull outline mimic. |
| **Fuel Tanks** | `tanks-fuel.html` | Fuel oil and diesel oil storage tank levels as fill-level widgets. |
| **Fresh Water** | `tanks-freshwater.html` | Potable / distilled fresh water tank levels as fill-level widgets. |
| **Navigation** | `navigation.html` | BNWAS watch-timer countdown with trend sparkline, Stage 1/Stage 2/BAM escalation cards, and the underlying navigation I/O. |
| **Alarm History** | `history.html` | Full event log from SQLite with severity/status charts and filters by severity, status (active/acked/cleared), and a tag/description search box. |
| **Settings & Diagnostics** | `settings.html` | Network/Modbus link status, per-module channel test buttons, session-only sensor calibration offset fields, and buzzer silence/un-silence controls. |

Every page keeps the same top bar and "Active Alarms" sidebar, so you can
acknowledge an alarm from any screen without losing context.

---

## 4. Core monitored parameters

- **Machinery** — main engine (RPM, lube oil pressure, jacket/sea-water
  cooling temps, turbocharger speed, scavenge air pressure, 6x exhaust gas
  temps, fuel day tank), two auxiliary generators (speed, load, lube oil
  pressure, cooling temp, exhaust temp), auxiliary boiler (steam pressure,
  water level, exhaust temp, flame failure, low-water cut-out), and an
  inert gas generator (O2 content, supply pressure, deck seal level,
  blower running, system fault).
- **Safety & Environment** — bilge high-water level in the engine room,
  pump room, and steering gear room; three fire detection zones
  (engine room, accommodation, cargo deck/pump room); watertight door
  open status at the collision bulkhead, engine room, and steering gear
  room.
- **Cargo & Tanks** — four liquid cargo tanks (level + temp), fuel oil and
  diesel oil storage tanks, fore/aft peak and wing ballast tanks, and two
  fresh water tanks.
- **Navigation** — BNWAS watch timer with Stage 1 (bridge audible/visual)
  and Stage 2 (backup officer/master call) escalation, plus a general
  bridge navigational alert (BAM) indicator.

## 5. Adding more IO points, tanks, or machinery parameters

Everything is driven by `config/io_points.json` — the simulator, the Modbus
client, the alarm engine, and the Machinery page all pick up new points
automatically. A few things need matching metadata to appear on the
*visual* pages:

- **Tank pages**: give each level/temp point a `tank_id`, `tank_name`, and
  `role` (`"level"` or `"temp"`) inside an `AI` module with
  `"group": "cargo"`, `"ballast"`, `"fuel"`, or `"freshwater"`. A new
  `tank_id` automatically becomes a new tank widget.
- **Engine mimic**: give the point an `engine_zone` matching one of the
  keys in the `ZONES` object at the top of `engine.html`'s script
  (`cyl1`...`cyl6`, `turbo`, `flywheel`, `sump`, `cooling`, `fueltank`).
  Multiple points can share a zone (they stack in the same callout box). To
  add a brand-new zone on the drawing, add an SVG shape plus a `{left, top}`
  percentage entry in `ZONES`.
- **Machinery / System Overview / Safety pages**: group new modules with
  `"group": "engine" | "power" | "boiler" | "igg" | "safety" | "navigation"`
  and add the tags you want featured to the relevant `tags:` / `PINS` /
  `SECTIONS` array in that page's script.

## 6. Connecting to real IO hardware instead of the simulator

Nothing in `modbus_client.py` or any page needs to change:

1. Stop `modbus_simulator.py` — don't run it, it's only a stand-in.
2. Edit `config/io_points.json` -> `"modbus"` block: set `host`/`port` to the
   real IO rack's IP and Modbus port, and `unit_id` to its slave ID.
3. Update each point's `address` to match the rack's documented Modbus
   register map (Kongsberg RIO cabinets, Beijer, Moxa, Wago, etc. all ship
   with one).
4. Restart the server.

## 6b. Running as a persistent Windows service (production)

The Modbus polling runs as a background task **inside** `uvicorn main:app`
itself (see `app/main.py`'s `startup` event) — so in production, against
real hardware, only **one process** needs to run continuously. You do
**not** need `modbus_simulator.py` at all once real IO is wired up; it's
demo-only.

Double-clicking a `.bat` file only keeps the app running while someone
stays logged in with that window open — not good enough for something
that has to survive reboots and unattended operation. Wrap it as a real
Windows service instead, using [NSSM](https://nssm.cc/) (free,
standard tool for this):

```powershell
# Run as Administrator, from wherever you put nssm.exe
nssm install AMS "C:\path\to\python.exe" "-m uvicorn main:app --host 0.0.0.0 --port 8000"
```

In the NSSM GUI that opens:
- **Application → Startup directory**: set to the `app\` folder (e.g.
  `C:\ams\kchief-demo\app`) — `main.py` resolves `config/` and `static/`
  relative to this.
- **Exit actions**: set failure action to *Restart the service*, so a
  crash self-heals instead of silently going dark.
- **General → Startup type**: *Automatic*, so it comes back after a
  reboot with nobody logged in.
- **I/O tab**: redirect stdout/stderr to log files (e.g.
  `C:\ams\logs\ams_stdout.log`) — a service has no console window, so
  without this any startup error (bad config, port conflict, Modbus
  connection failure) is invisible.

Then:
```powershell
nssm start AMS
```
Check `services.msc` — "AMS" should show *Running*. Reboot the machine
without logging in and confirm it comes back up on its own; that's the
real test.

Once the service is running headless, `Launch AMS (App Window).bat`
becomes a pure **viewer**: it detects the service is already up on port
8000 and just opens a window onto it instead of starting a second copy.
Closing that window only closes the view — the service keeps running and
logging alarms underneath.

## 7. Exposing the server to the internet

For remote monitoring (e.g. shore office access) **do not** port-forward
the Modbus TCP port (502/5020) to the internet — it has no authentication
and is a direct path to vessel control systems. Instead:

- Put the **web server** (port 8000) behind a reverse proxy (nginx/Caddy)
  with TLS and basic auth, or an identity-aware proxy.
- Or better: keep everything on the vessel's local network and reach it
  through a **VPN** (site-to-site or WireGuard/Tailscale) so the AMS is
  never directly internet-facing.
- Keep Modbus itself on an isolated OT VLAN, reachable only by this server.

## 8. Troubleshooting

- **Any `ImportError`/`AttributeError` mentioning `ModbusSlaveContext`,
  `ModbusDeviceContext`, `SimData`, or `setValues`** — pymodbus has been
  rewriting its server datastore internals across recent releases (3.11
  through the 4.0 line), breaking the classic API multiple times in a row.
  `requirements.txt` pins `pymodbus==3.6.9`, a stable release from before
  that rewrite, which is what this project's code is written against. If
  you see errors like these, check `pip show pymodbus` — if it's not
  3.6.9, run:
  ```
  pip uninstall pymodbus -y
  pip install pymodbus==3.6.9
  ```
- **`run_demo.sh` fails to run on Windows** — it's a bash script. On plain
  PowerShell/CMD, run the two processes directly instead (see the two
  commands in §1), or run the script from WSL / Git Bash.
- **Port 8000 or 5020 already in use** — another process is bound to it;
  stop it or change the port in `config/io_points.json` (`modbus.port`) and
  the `uvicorn ... --port` argument.

## 9. Notes on fidelity to real K-Chief-style systems

This demo mirrors the *shape* of a K-Chief-style AMS (tag-based IO, alarm
priorities, ack/silence workflow, tank/engine/safety visualization, event
log, BNWAS) but simplifies a lot: no redundant controllers, no
class-approved data logger, no printer/hardcopy alarm log, no operator
login/role separation, and a much smaller point count than a real vessel
(which can have thousands of tags across dozens of IO racks and many more
tanks). The "Settings & Diagnostics" calibration offsets are session-only
and for demonstration — a real AMS stores calibration in the IO rack or a
class-approved config database. Treat this demo as a starting skeleton to
extend, not a drop-in replacement.
