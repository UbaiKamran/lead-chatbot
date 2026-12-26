"""SQLite storage. One connection guarded by a lock; every query is short."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone

from .config import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  workspace TEXT NOT NULL DEFAULT 'default',
  business TEXT NOT NULL DEFAULT '',
  name TEXT NOT NULL, email TEXT, phone TEXT,
  service TEXT NOT NULL, preferred_time TEXT NOT NULL,
  language TEXT NOT NULL DEFAULT 'en',
  status TEXT NOT NULL DEFAULT 'new',
  score TEXT, score_points INTEGER, score_reason TEXT,
  summary TEXT, draft_subject TEXT, draft_body TEXT,
  draft_status TEXT NOT NULL DEFAULT 'none',
  visits INTEGER NOT NULL DEFAULT 1,
  is_sample INTEGER NOT NULL DEFAULT 0,
  consent_at TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS leads_email ON leads(workspace, email);
CREATE INDEX IF NOT EXISTS leads_phone ON leads(workspace, phone);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  role TEXT NOT NULL, text TEXT NOT NULL,
  sources TEXT NOT NULL DEFAULT '[]', kind TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS steps (
  lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
  step TEXT NOT NULL, state TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  PRIMARY KEY (lead_id, step)
);
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, origin TEXT NOT NULL,
  size INTEGER NOT NULL, chunks INTEGER NOT NULL, digest TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def connect() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            DATA.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(DATA / "app.db", check_same_thread=False,
                                    isolation_level=None, timeout=10)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=ON")
            _conn.executescript(SCHEMA)
        return _conn


def close() -> None:
    global _conn
    with _lock:
        if _conn:
            _conn.close()
        _conn = None


def rows(sql: str, *args) -> list[dict]:
    with _lock:
        return [dict(r) for r in connect().execute(sql, args)]


def one(sql: str, *args) -> dict | None:
    found = rows(sql, *args)
    return found[0] if found else None


def run(sql: str, *args) -> sqlite3.Cursor:
    with _lock:
        return connect().execute(sql, args)


class transaction:
    """All statements inside succeed together or not at all."""
    def __enter__(self):
        _lock.acquire()
        connect().execute("BEGIN IMMEDIATE")

    def __exit__(self, kind, *_):
        try:
            connect().execute("ROLLBACK" if kind else "COMMIT")
        finally:
            _lock.release()


def insert(table: str, **values) -> int:
    names = ", ".join(values)
    marks = ", ".join("?" * len(values))
    return run(f"INSERT INTO {table} ({names}) VALUES ({marks})", *values.values()).lastrowid


def update_lead(lead_id: int, **values) -> None:
    values["updated_at"] = now()
    sets = ", ".join(f"{k} = ?" for k in values)
    run(f"UPDATE leads SET {sets} WHERE id = ?", *values.values(), lead_id)


def lead_messages(lead_id: int) -> list[dict]:
    found = rows("SELECT role, text, sources, kind, created_at FROM messages WHERE lead_id = ? ORDER BY id", lead_id)
    for m in found:
        m["sources"] = json.loads(m["sources"])
    return found


def add_messages(lead_id: int, messages: list[dict]) -> None:
    for m in messages:
        insert("messages", lead_id=lead_id, role=m["role"], text=m["text"],
               sources=json.dumps(m.get("sources", [])), kind=m.get("kind", ""),
               created_at=m.get("created_at") or now())
