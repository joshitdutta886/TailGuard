"""Stores recordings and their events in a small SQLite file (data/tailguard.db)."""

import json
import os
import sqlite3
from datetime import datetime

import config

DB_PATH = os.path.join(config.DATA_DIR, "tailguard.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS recordings (
    id INTEGER PRIMARY KEY,
    filename TEXT,
    status TEXT DEFAULT 'new',      -- new, processing, completed, failed
    progress INTEGER DEFAULT 0,     -- percent
    door TEXT,                      -- door corners as JSON
    duration REAL,
    frames INTEGER,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    key TEXT UNIQUE,                -- lets the detector update an event it already saved
    recording_id INTEGER,
    kind TEXT,                      -- tailgating or loitering
    severity TEXT,                  -- MEDIUM or HIGH
    title TEXT,
    video_time REAL,                -- seconds into the video when it started
    duration REAL,
    snapshot TEXT,
    reviewed INTEGER DEFAULT 0,
    created_at TEXT
);
"""


def now():
    return datetime.now().isoformat(timespec="seconds")


def query(sql, args=()):
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    rows = [dict(row) for row in con.execute(sql, args)]
    con.close()
    return rows


def query_one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql, args=()):
    con = sqlite3.connect(DB_PATH)
    with con:
        new_id = con.execute(sql, args).lastrowid
    con.close()
    return new_id


def init():
    os.makedirs(config.DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    con.close()


# ---------- recordings ----------

def add_recording(filename):
    return execute("INSERT INTO recordings (filename, created_at) VALUES (?, ?)", (filename, now()))


def get_recording(recording_id):
    return query_one("SELECT * FROM recordings WHERE id = ?", (recording_id,))


def all_recordings():
    return query("SELECT * FROM recordings ORDER BY id DESC")


def update_recording(recording_id, **values):
    columns = ", ".join(f"{name} = ?" for name in values)
    execute(f"UPDATE recordings SET {columns} WHERE id = ?", (*values.values(), recording_id))


def delete_recording(recording_id):
    execute("DELETE FROM events WHERE recording_id = ?", (recording_id,))
    execute("DELETE FROM recordings WHERE id = ?", (recording_id,))


def last_door():
    """The door corners used most recently, so the same door doesn't need marking twice."""
    row = query_one("SELECT door FROM recordings WHERE door IS NOT NULL ORDER BY id DESC LIMIT 1")
    return json.loads(row["door"]) if row else None


# ---------- events ----------

def save_event(recording_id, event, snapshot):
    """Insert a new event, or update it if the detector sends the same key again."""
    execute("""INSERT INTO events (key, recording_id, kind, severity, title,
                                   video_time, duration, snapshot, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET severity = excluded.severity,
                   title = excluded.title, duration = excluded.duration""",
            (f"{recording_id}-{event['key']}", recording_id, event["kind"], event["severity"],
             event["title"], event["time"], event["duration"], snapshot, now()))


def get_events(kind=None, unreviewed=False, recording_id=None, limit=200):
    conditions, args = [], []
    if kind:
        conditions.append("e.kind = ?")
        args.append(kind)
    if unreviewed:
        conditions.append("e.reviewed = 0")
    if recording_id:
        conditions.append("e.recording_id = ?")
        args.append(recording_id)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return query(f"""SELECT e.*, r.filename FROM events e
                     JOIN recordings r ON r.id = e.recording_id
                     {where} ORDER BY e.id DESC LIMIT ?""", (*args, limit))


def mark_reviewed(event_id):
    execute("UPDATE events SET reviewed = 1 WHERE id = ?", (event_id,))


def event_counts():
    return query_one("""SELECT
        COALESCE(SUM(kind = 'tailgating'), 0) AS tailgating,
        COALESCE(SUM(kind = 'loitering'), 0) AS loitering,
        COALESCE(SUM(reviewed = 0), 0) AS unreviewed
        FROM events""")
