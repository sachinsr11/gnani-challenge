"""SQLite storage for customers and timeline items (call lines, SMS, WhatsApp)."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from app.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    name TEXT, phone TEXT, policy TEXT, claim_id TEXT, hospital TEXT, issue TEXT
);
CREATE TABLE IF NOT EXISTS calls (
    call_id TEXT PRIMARY KEY,
    customer_id TEXT REFERENCES customers(customer_id),
    started_at TEXT, duration REAL, audio_file TEXT,
    source TEXT NOT NULL DEFAULT 'seed',    -- seed | upload
    speakers TEXT NOT NULL DEFAULT 'channel' -- channel (stereo) | diarised (mono, estimated)
);
CREATE TABLE IF NOT EXISTS items (
    item_id TEXT PRIMARY KEY,
    customer_id TEXT REFERENCES customers(customer_id),
    kind TEXT CHECK (kind IN ('call_line', 'sms', 'whatsapp')),
    ts TEXT,
    speaker TEXT,          -- agent | customer (calls); in | out (messages)
    text_raw TEXT,         -- as transcribed / as typed
    text_roman TEXT,       -- Roman (Tanglish) view
    text_en TEXT,          -- English view
    call_id TEXT,
    start_s REAL, end_s REAL,
    source TEXT NOT NULL DEFAULT 'seed'   -- seed | upload
);
CREATE INDEX IF NOT EXISTS items_customer ON items(customer_id, ts);
"""


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def reset() -> None:
    with connect() as con:
        con.executescript(
            "DROP TABLE IF EXISTS items; DROP TABLE IF EXISTS calls; DROP TABLE IF EXISTS customers;"
        )
        con.executescript(SCHEMA)


def ensure_schema() -> None:
    """Create tables if missing and add columns introduced after the first release."""
    with connect() as con:
        con.executescript(SCHEMA)
        added = [
            ("items", "source", "TEXT NOT NULL DEFAULT 'seed'"),
            ("calls", "source", "TEXT NOT NULL DEFAULT 'seed'"),
            ("calls", "speakers", "TEXT NOT NULL DEFAULT 'channel'"),
        ]
        for table, column, decl in added:
            cols = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def all_items(source: str | None = None) -> list[dict]:
    with connect() as con:
        if source:
            rows = con.execute("SELECT * FROM items WHERE source=? ORDER BY customer_id, ts", (source,))
        else:
            rows = con.execute("SELECT * FROM items ORDER BY customer_id, ts")
        return [dict(r) for r in rows]


def upload_count() -> int:
    with connect() as con:
        return con.execute("SELECT COUNT(*) FROM items WHERE source='upload'").fetchone()[0]


def next_id(prefix: str, table: str, column: str, exclude: set[str] | frozenset = frozenset()) -> str:
    """Next free id of the form <prefix><n>, e.g. C01-up3, skipping ids in `exclude`."""
    with connect() as con:
        taken = {r[0] for r in con.execute(f"SELECT {column} FROM {table} WHERE {column} LIKE ?", (prefix + "%",))}
    taken |= set(exclude)
    n = 1
    while f"{prefix}{n}" in taken:
        n += 1
    return f"{prefix}{n}"


def delete_uploads() -> list[str]:
    """Remove everything added through the app. Returns uploaded audio paths (relative to AUDIO_DIR)."""
    with connect() as con:
        files = [r[0] for r in con.execute("SELECT audio_file FROM calls WHERE source='upload'")]
        con.execute("DELETE FROM items WHERE source='upload'")
        con.execute("DELETE FROM calls WHERE source='upload'")
    return files


def customers() -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM customers ORDER BY customer_id")]


def customer(customer_id: str) -> dict | None:
    with connect() as con:
        r = con.execute("SELECT * FROM customers WHERE customer_id=?", (customer_id,)).fetchone()
        return dict(r) if r else None


def timeline(customer_id: str) -> list[dict]:
    with connect() as con:
        return [
            dict(r)
            for r in con.execute(
                "SELECT * FROM items WHERE customer_id=? ORDER BY ts, start_s", (customer_id,)
            )
        ]


def calls(customer_id: str) -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM calls WHERE customer_id=?", (customer_id,))]
