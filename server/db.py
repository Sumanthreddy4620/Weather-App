"""SQLite storage shared with the original Field Weather database."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    fetched_at TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS daily_temperatures (
    request_id INTEGER NOT NULL REFERENCES weather_requests(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    low REAL NOT NULL,
    high REAL NOT NULL,
    PRIMARY KEY (request_id, date)
) STRICT;
"""
FIELDS = "id, name, latitude, longitude, start_date AS start, end_date AS end, fetched_at AS fetchedAt"


def read_snapshot(db, request_id):
    record = db.execute(f"SELECT {FIELDS} FROM weather_requests WHERE id = ?", (request_id,)).fetchone()
    if record is None:
        return None
    days = db.execute(
        "SELECT date, low, high FROM daily_temperatures WHERE request_id = ? ORDER BY date", (request_id,),
    )
    return {**dict(record), "days": [dict(day) for day in days]}


@contextmanager
def connect(filename):
    db = sqlite3.connect(filename, timeout=3, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        yield db
    finally:
        db.close()


def initialize_database(filename):
    filename.parent.mkdir(parents=True, exist_ok=True)
    with connect(filename) as db:
        db.executescript(SCHEMA)


def list_requests(filename):
    with connect(filename) as db:
        return [dict(row) for row in db.execute(f"SELECT {FIELDS} FROM weather_requests ORDER BY fetched_at DESC, id DESC")]


def get_request(filename, request_id):
    with connect(filename) as db, db:
        db.execute("BEGIN")
        return read_snapshot(db, request_id)


def save_request(filename, name, point, dates, daily, request_id=None):
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    values = (name, point["latitude"], point["longitude"], dates[0], dates[-1], fetched_at)
    with connect(filename) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if request_id is None:
            result = db.execute(
                """INSERT INTO weather_requests (name, latitude, longitude, start_date, end_date, fetched_at)
                VALUES (?, ?, ?, ?, ?, ?)""", values,
            )
            request_id = result.lastrowid
        else:
            result = db.execute(
                """UPDATE weather_requests SET name = ?, latitude = ?, longitude = ?,
                start_date = ?, end_date = ?, fetched_at = ? WHERE id = ?""", (*values, request_id),
            )
            if not result.rowcount:
                return None
            db.execute("DELETE FROM daily_temperatures WHERE request_id = ?", (request_id,))
        db.executemany(
            "INSERT INTO daily_temperatures VALUES (?, ?, ?, ?)",
            ((request_id, *day) for day in daily),
        )
        return read_snapshot(db, request_id)


def delete_request(filename, request_id):
    with connect(filename) as db:
        return bool(db.execute("DELETE FROM weather_requests WHERE id = ?", (request_id,)).rowcount)


def export_rows(filename):
    with connect(filename) as db:
        return db.execute("""
            SELECT name, latitude, longitude, start_date, end_date, fetched_at, date, low, high
            FROM weather_requests JOIN daily_temperatures ON request_id = id
            ORDER BY id, date
        """).fetchall()
