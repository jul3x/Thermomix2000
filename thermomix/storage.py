import os
import sqlite3
import time
from contextlib import closing

from thermomix import config

DB_PATH = getattr(config, "DB_PATH",
                  os.path.join(os.path.dirname(__file__), "readings.db"))
LOG_INTERVAL = getattr(config, "LOG_INTERVAL", 60)  # seconds
RETENTION_DAYS = getattr(config, "RETENTION_DAYS", 30)

# Upper bound of points returned for a chart - longer ranges are averaged
MAX_CHART_POINTS = 720

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    ts INTEGER NOT NULL,
    address INTEGER NOT NULL,
    value REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS readings_address_ts ON readings (address, ts);
CREATE INDEX IF NOT EXISTS readings_ts ON readings (ts);
"""


def connect_writer():
    directory = os.path.dirname(DB_PATH)
    if directory:
        os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def connect_reader():
    """Read-only connection. Raises sqlite3.OperationalError when the
    database does not exist yet (logger has never run)."""
    return sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=5)


def insert_readings(conn, ts, values):
    with conn:
        conn.executemany(
            "INSERT INTO readings (ts, address, value) VALUES (?, ?, ?)",
            [(ts, address, value) for address, value in values.items()])


def purge_old(conn, now=None):
    now = time.time() if now is None else now
    cutoff = int(now - RETENTION_DAYS * 24 * 3600)
    with conn:
        return conn.execute("DELETE FROM readings WHERE ts < ?",
                            (cutoff,)).rowcount


def get_latest(addresses):
    try:
        with closing(connect_reader()) as conn:
            latest = {}
            for address in addresses:
                row = conn.execute(
                    "SELECT ts, value FROM readings WHERE address = ? "
                    "ORDER BY ts DESC LIMIT 1", (address,)).fetchone()
                if row:
                    latest[address] = {"ts": row[0], "value": row[1]}
            return latest
    except sqlite3.OperationalError:
        return {}


def get_history(address, hours, now=None):
    now = int(time.time() if now is None else now)
    since = now - int(hours * 3600)
    bucket = max(LOG_INTERVAL, (now - since) // MAX_CHART_POINTS)
    try:
        with closing(connect_reader()) as conn:
            rows = conn.execute(
                "SELECT (ts / :b) * :b AS t, AVG(value), MIN(value), "
                "MAX(value) FROM readings "
                "WHERE address = :a AND ts >= :since "
                "GROUP BY ts / :b ORDER BY t",
                {"a": address, "since": since, "b": bucket}).fetchall()
    except sqlite3.OperationalError:
        rows = []
    return {
        "address": address,
        "from": since,
        "to": now,
        "bucket": bucket,
        "points": [{"ts": t, "value": round(avg, 2), "min": mn, "max": mx}
                   for t, avg, mn, mx in rows],
    }
