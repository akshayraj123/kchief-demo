"""
Lightweight SQLite alarm/event log.
Kept synchronous + tiny on purpose - this is a demo, not a production historian.
For a real vessel system, swap this for a proper time-series DB and mirror
events to the class-approved data logger per IMO / class alarm requirements.
"""
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "alarms.db"
DB_PATH.parent.mkdir(exist_ok=True)

_lock = threading.Lock()


def _conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _lock, _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alarm_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tag TEXT NOT NULL,
                description TEXT,
                alarm_type TEXT,
                priority TEXT,
                value TEXT,
                active_ts TEXT,
                ack_ts TEXT,
                ack_by TEXT,
                cleared_ts TEXT
            )
        """)
        conn.commit()


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def log_new_alarm(tag, description, alarm_type, priority, value):
    with _lock, _conn() as conn:
        cur = conn.execute(
            "INSERT INTO alarm_events (tag, description, alarm_type, priority, value, active_ts) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (tag, description, alarm_type, priority, str(value), now_iso()),
        )
        conn.commit()
        return cur.lastrowid


def ack_alarm(row_id, ack_by="OPERATOR"):
    with _lock, _conn() as conn:
        conn.execute(
            "UPDATE alarm_events SET ack_ts=?, ack_by=? WHERE id=? AND ack_ts IS NULL",
            (now_iso(), ack_by, row_id),
        )
        conn.commit()


def clear_alarm(row_id):
    with _lock, _conn() as conn:
        conn.execute(
            "UPDATE alarm_events SET cleared_ts=? WHERE id=? AND cleared_ts IS NULL",
            (now_iso(), row_id),
        )
        conn.commit()


def get_history(limit=200):
    with _lock, _conn() as conn:
        cur = conn.execute(
            "SELECT * FROM alarm_events ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in cur.fetchall()]
