"""SQLite access: connection handling, migrations, and the named-query loader.

No ORM. Queries live in app/sql/*.sql and are addressed by name, so every statement
the application runs is readable as plain SQL.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from .config import settings

SQL_DIR = Path(__file__).parent / "sql"
MIGRATIONS_DIR = Path(__file__).parent.parent / "migrations"

_QUERIES: dict[str, str] = {}


def load_queries() -> dict[str, str]:
    """Parse every .sql file into {name: statement}."""
    if _QUERIES:
        return _QUERIES
    for path in sorted(SQL_DIR.glob("*.sql")):
        blocks = re.split(r"^--\s*name:\s*(\w+)\s*$", path.read_text(), flags=re.M)
        # blocks = [preamble, name1, body1, name2, body2, ...]
        for name, body in zip(blocks[1::2], blocks[2::2]):
            _QUERIES[name] = body.strip()
    return _QUERIES


def sql(name: str) -> str:
    queries = load_queries()
    if name not in queries:
        raise KeyError(f"unknown query '{name}' — check app/sql/*.sql")
    return queries[name]


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.database_path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def get_db() -> Iterable[sqlite3.Connection]:
    """FastAPI dependency — one connection per request."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


# ---------- small query helpers (parameters are always bound, never formatted) ----

def fetch_one(conn: sqlite3.Connection, name: str, params: dict[str, Any] | None = None):
    return conn.execute(sql(name), params or {}).fetchone()


def fetch_all(conn: sqlite3.Connection, name: str, params: dict[str, Any] | None = None):
    return conn.execute(sql(name), params or {}).fetchall()


def execute(conn: sqlite3.Connection, name: str, params: dict[str, Any] | None = None):
    return conn.execute(sql(name), params or {})


# ---------- migrations ------------------------------------------------------------

def migrate(db_path: str | None = None) -> list[str]:
    """Apply any migration files not yet recorded. Returns the ones applied."""
    path = db_path or settings.database_path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " filename TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    done = {r[0] for r in conn.execute("SELECT filename FROM schema_migrations")}
    applied: list[str] = []
    for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if f.name in done:
            continue
        conn.executescript(f.read_text())
        conn.execute("INSERT INTO schema_migrations (filename) VALUES (?)", (f.name,))
        applied.append(f.name)
    conn.close()
    return applied
