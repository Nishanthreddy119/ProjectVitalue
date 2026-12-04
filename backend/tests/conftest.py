"""Shared fixtures for the Sprint 2 and 3 tests.

Test isolation here is done belt-and-braces, for a reason worth recording.

`app/config.py` builds `Settings` as a frozen dataclass whose field defaults call
`os.getenv` when the *class is defined* — at import time, once. So `VITALUE_DB` has to
be set before anything under `app` is first imported, which is what the block below
does at module scope (pytest imports conftest before any test module).

That alone proved fragile: whether it takes effect depends on import ordering that a
stale `__pycache__`, a plugin, or a different invocation can change, and when it
silently fails the symptom is baffling — rows written by the loader's
deliberately-bad-CSV tests accumulate in the real development database, and nine
unrelated assertions start reporting one extra hospital.

So the fixtures no longer trust it. Every test truncates the catalogue tables on the
connection the application is actually using, whichever database that turns out to be.
That is deterministic regardless of import order, and it cannot leave one test's rows
visible to the next.

Only the catalogue tables are cleared. `procedures`, `procedure_aliases` and `plans`
are migration seeds and are left alone; `users` is Sprint 1's and is never touched.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
FIXTURE = TESTS / "fixtures" / "rates_sample.csv"

# ---- best effort, before `app` is imported anywhere ------------------------------
_TMP_DIR = Path(tempfile.mkdtemp(prefix="vitalue-tests-"))
os.environ["VITALUE_DB"] = str(_TMP_DIR / "test.db")

# Blank any real mail credentials for the duration of the suite, so a test run can
# never reach a live SMTP server with the developer's own account.
for _var in ("VITALUE_SMTP_USER", "VITALUE_SMTP_PASSWORD"):
    os.environ[_var] = ""
# ----------------------------------------------------------------------------------

import pytest                                                        # noqa: E402

# Cleared before every test, children first so foreign keys never block a delete.
VOLATILE_TABLES = ("rates", "networks", "hospitals", "payers")


def _connect() -> sqlite3.Connection:
    """Open a connection the same way the application does.

    Sprint 1's db module may name this `connect` or `get_connection`; both are
    accepted so this suite does not depend on an implementation detail of a module it
    did not write.
    """
    from app import db

    opener = getattr(db, "connect", None) or getattr(db, "get_connection", None)
    if opener is not None:
        connection = opener()
    else:
        # Last resort: open the configured path directly.
        from app.config import settings
        connection = sqlite3.connect(settings.database_path)

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@pytest.fixture()
def migrated():
    """Every migration applied, and the catalogue emptied."""
    from app import db

    db.migrate()

    connection = _connect()
    for table in VOLATILE_TABLES:
        try:
            connection.execute(f"DELETE FROM {table}")
        except sqlite3.OperationalError:
            pass                      # table not in this schema version; nothing to do
    connection.commit()
    connection.close()
    return True


@pytest.fixture()
def db_path(migrated) -> Path:
    from app.config import settings
    return Path(settings.database_path)


@pytest.fixture()
def conn(migrated) -> sqlite3.Connection:
    connection = _connect()
    yield connection
    connection.close()


@pytest.fixture()
def loaded(conn):
    """A database with the synthetic snapshot loaded."""
    from app import catalogue
    catalogue.load_snapshot(conn, FIXTURE, retrieved_on="2026-11-03")
    return conn


@pytest.fixture()
def client(loaded):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.routes_estimate import router

    app = FastAPI()
    app.include_router(router)
    return TestClient(app)
