# AVATEC AMS demo — architecture review & offset-bug fix

## 1. Root cause of the reported bug

**Symptom:** an offset entered on *Settings → Sensor Offsets* did not show up
on Machinery / Overview / Engine Mimic / Tanks pages.

**Root cause:** this app is a classic multi-page site — every nav link is a
full browser navigation, not an SPA route. `common.js` kept the calibration
offsets in a plain JS object (`AMS._offsets`) that only existed inside
`common.js`'s module closure **for that one page load**. The moment the
operator clicked away from Settings to any other page, a brand-new JS
context was created and `_offsets` reset to `{}` — the offset was gone
before it could ever "reflect" anywhere. It also never survived a page
refresh, and two tabs open on the same vessel workstation would each have
their own, contradictory idea of the offset.

A secondary bug compounded it: `tanks-fuel.html` and `tanks-freshwater.html`
read `level.value` directly instead of going through `AMS.fmtValue()`, so
even *within* a single page load those two views ignored the offset
entirely.

## 2. Why the old design was wrong, per real AMS practice

Every class-approved AMS this was modeled on — **Kongsberg K-Chief 600**,
**Terasaki AMS**, **Adaptek/Aconis AMS**, **Lyngsø Marine AMS** — applies
signal conditioning (scaling, linearization, and calibration offset)
**once, centrally, in the monitoring processor**, before the value is
distributed to the operator stations (OS) over the redundant process
network. A display unit never computes its own copy of an engineering
value; it only renders whatever the processor already calibrated. This is
what guarantees every ECR/bridge display, printer log, and alarm limit
agree with each other and with the class data logger.

The old design inverted that: the *browser* computed the adjusted value,
per tab, from a value it had no durable copy of. That's the actual defect
class, not just a display glitch.

## 3. Fix implemented (server is now the single source of truth)

- **`app/database.py`** — new `calibration_offsets` table; offsets are
  persisted like everything else safety/operations related (mirrors how a
  real AMS logs calibration changes for audit).
- **`app/modbus_client.py`** (`IOState`) — offsets now live on the
  server-side `IOState` and are applied **once**, right after scaling the
  raw register, before the value is stored or broadcast:
  `value = raw*scale + offset`. The pre-offset engineering value is kept
  as `value_uncal` for the Settings "Raw Value" column.
- **Alarm evaluation now uses the calibrated value**, not the raw scaled
  value (`alarm_engine.update(..., calibrated)`). This fixes a related
  correctness issue: previously a sensor offset changed what was *shown*
  but not what tripped HH/H/L/LL — exactly the kind of mismatch a class
  surveyor would flag.
- **`app/main.py`** — new `GET /api/calibration` / `POST /api/calibration`
  endpoints; offsets are restored from the DB on startup and pushed to
  every connected client on every state broadcast (`msg.offsets`), so any
  number of open tabs/workstations stay in sync in real time, same as a
  real multi-OS AMS network.
- **`static/common.js`** — `AMS.setOffset()` now posts to the server
  instead of mutating a local variable; `AMS.getOffset()`/`fmtValue()`/
  `gaugeBar()` read the already-calibrated `point.value` broadcast by the
  server. Because calibration is now baked into `point.value` centrally,
  the `tanks-fuel.html` / `tanks-freshwater.html` bug is fixed for free —
  there's no longer a second, divergent code path to bypass.
- **`static/settings.html`** — the offset input now loads the
  currently-persisted value on first render and is debounced before
  posting, so it matches what every other page shows immediately after the
  next broadcast (typically < 1s, bounded by `poll_interval_s`).

## 4. Further alignment with K-Chief / Terasaki / Aconis / Lyngsø-style AMS

These are recommended next steps, not implemented in this pass (flagging
them because they came up while reviewing the codebase against how those
systems are built):

1. **Alarm philosophy (ISA-18.2 / EEMUA 191 / IACS UR E10)** — add
   alarm priority *rationalization* metadata (cause, consequence, operator
   action) per tag in `io_points.json`, and enforce alarm-flood/shelving
   limits; the current three-tier CRITICAL/WARNING/STATUS model is a
   reasonable start but has no first-up/sequence-of-events (SOE) capture,
   which class rules for AMS typically expect.
2. **Redundant network / dual processor model** — a real AMS runs the
   monitoring processor (or a hot-standby pair) independently of any HMI;
   this demo already separates `app/` (processor) from `static/` (HMI),
   which is the right shape — the offset fix reinforces that boundary by
   making calibration a processor-side responsibility.
3. **User roles / audit trail** — offsets, inhibits, and DO writes should
   require an operator login and be attributed (the new
   `calibration_offsets.updated_by` column is a first step; `ack_by` for
   alarms already exists). Alarm inhibit is still deliberately session-only
   in this demo — the same "reset on navigation" pattern the offset bug
   had — worth revisiting with the same fix if inhibit is meant to be
   durable in your deployment.
4. **Historian** — `database.py` explicitly says to swap SQLite for a
   proper time-series historian in production; that's still true and now
   also applies to calibration-change history if class approval requires
   it.
5. **Modbus resilience** — point config already documents "just repoint
   host/port at the real rack," which matches K-Chief/Terasaki practice of
   remote-IO over Modbus TCP; consider adding per-module watchdog/staleness
   flags distinct from the single global `connected` flag, since a real
   AMS reports link health per remote I/O cabinet, not just per master.

## 5. Testing this locally

```
pip install -r requirements.txt
python app/modbus_simulator.py &      # fake IO rack
uvicorn app.main:app --app-dir app --reload
```
Open Settings, set an offset on any AI tag, then check Machinery/Overview/
Engine Mimic/Tanks in another tab — the adjusted value now matches
immediately and survives a refresh.
