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
    started_at TEXT, duration REAL, audio_file TEXT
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
    start_s REAL, end_s REAL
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


def all_items() -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM items ORDER BY customer_id, ts")]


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
