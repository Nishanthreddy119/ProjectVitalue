"""The sign-in attempt limit.

These tests drive the clock rather than the wall, so the fifteen-minute window is
exercised in full without the suite taking fifteen minutes. The database is built
from the migration file itself, so a change to the schema that the module does not
expect fails here rather than in production.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import lockout

MIGRATION = Path(__file__).resolve().parent.parent / "migrations" / "007_login_attempts.sql"
T0 = datetime(2026, 11, 16, 9, 0, 0, tzinfo=timezone.utc)
EMAIL = "patient@example.com"


@pytest.fixture()
def conn() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(MIGRATION.read_text(encoding="utf-8"))
    yield c
    c.close()


def fail(conn, at, email=EMAIL):
    return lockout.record_failure(conn, email, now=at)


# ------------------------------------------------------------- the basic rule ----
def test_a_fresh_address_is_not_locked(conn):
    assert lockout.seconds_remaining(conn, EMAIL, now=T0) == 0
    assert lockout.attempts_remaining(conn, EMAIL, now=T0) == 3


def test_two_failures_do_not_lock(conn):
    assert fail(conn, T0) == 0
    assert fail(conn, T0 + timedelta(seconds=5)) == 0
    assert lockout.seconds_remaining(conn, EMAIL, now=T0 + timedelta(seconds=6)) == 0
    assert lockout.attempts_remaining(conn, EMAIL, now=T0 + timedelta(seconds=6)) == 1


def test_the_third_failure_locks_for_fifteen_minutes(conn):
    fail(conn, T0)
    fail(conn, T0 + timedelta(seconds=5))
    assert fail(conn, T0 + timedelta(seconds=10)) == 900
    assert lockout.seconds_remaining(conn, EMAIL, now=T0 + timedelta(seconds=10)) == 900
    assert lockout.attempts_remaining(conn, EMAIL, now=T0 + timedelta(seconds=10)) == 0


def test_the_lock_expires_on_its_own(conn):
    for offset in (0, 5, 10):
        fail(conn, T0 + timedelta(seconds=offset))
    just_before = T0 + timedelta(seconds=10) + timedelta(minutes=15) - timedelta(seconds=1)
    assert lockout.seconds_remaining(conn, EMAIL, now=just_before) == 1
    just_after = T0 + timedelta(seconds=10) + timedelta(minutes=15, seconds=1)
    assert lockout.seconds_remaining(conn, EMAIL, now=just_after) == 0


def test_remaining_seconds_round_up_so_a_caller_never_promises_too_early(conn):
    for offset in (0, 1, 2):
        fail(conn, T0 + timedelta(seconds=offset))
    # 0.4s of the lock left: the honest answer is "1 more second", not "0".
    nearly = T0 + timedelta(seconds=2) + timedelta(minutes=15) - timedelta(milliseconds=400)
    assert lockout.seconds_remaining(conn, EMAIL, now=nearly) == 1


# ------------------------------------------------------- the count has a window --
def test_a_stale_failure_does_not_count(conn):
    fail(conn, T0)
    fail(conn, T0 + timedelta(seconds=5))
    # Twenty minutes later the earlier two are forgotten, so this is attempt one.
    assert fail(conn, T0 + timedelta(minutes=20)) == 0
    assert lockout.attempts_remaining(conn, EMAIL, now=T0 + timedelta(minutes=20)) == 2


def test_failures_inside_the_window_accumulate_across_a_gap(conn):
    fail(conn, T0)
    fail(conn, T0 + timedelta(minutes=10))
    assert fail(conn, T0 + timedelta(minutes=19)) == 900


# ------------------------------------------------------------------ clearing ----
def test_success_clears_the_count(conn):
    fail(conn, T0)
    fail(conn, T0 + timedelta(seconds=5))
    lockout.clear(conn, EMAIL)
    assert lockout.attempts_remaining(conn, EMAIL, now=T0 + timedelta(seconds=6)) == 3


def test_clearing_releases_an_active_lock(conn):
    for offset in (0, 1, 2):
        fail(conn, T0 + timedelta(seconds=offset))
    assert lockout.seconds_remaining(conn, EMAIL, now=T0 + timedelta(seconds=3)) > 0
    lockout.clear(conn, EMAIL)
    assert lockout.seconds_remaining(conn, EMAIL, now=T0 + timedelta(seconds=3)) == 0


# ------------------------------------------------------- identity of the key ----
def test_case_and_padding_are_the_same_account(conn):
    fail(conn, T0, "Patient@Example.com")
    fail(conn, T0 + timedelta(seconds=1), "  patient@example.com  ")
    assert fail(conn, T0 + timedelta(seconds=2), "PATIENT@EXAMPLE.COM") == 900
    assert lockout.seconds_remaining(conn, EMAIL, now=T0 + timedelta(seconds=2)) == 900


def test_accounts_are_locked_independently(conn):
    for offset in (0, 1, 2):
        fail(conn, T0 + timedelta(seconds=offset), "one@example.com")
    locked_at = T0 + timedelta(seconds=2)
    assert lockout.seconds_remaining(conn, "one@example.com", now=locked_at) == 900
    assert lockout.seconds_remaining(conn, "two@example.com", now=locked_at) == 0


def test_an_unregistered_address_locks_the_same_way(conn):
    """The whole point: a lockout must not reveal that an account exists."""
    for offset in (0, 1, 2):
        fail(conn, T0 + timedelta(seconds=offset), "nobody@example.com")
    assert lockout.seconds_remaining(
        conn, "nobody@example.com", now=T0 + timedelta(seconds=2)
    ) == 900


# ---------------------------------------------------------------- housekeeping --
def test_purge_removes_only_settled_rows(conn):
    for offset in (0, 1, 2):
        fail(conn, T0 + timedelta(seconds=offset), "locked@example.com")
    fail(conn, T0, "recent@example.com")
    fail(conn, T0 - timedelta(hours=2), "ancient@example.com")

    removed = lockout.purge(conn, now=T0 + timedelta(seconds=3))
    assert removed == 1
    assert lockout.seconds_remaining(
        conn, "locked@example.com", now=T0 + timedelta(seconds=2)
    ) == 900
    assert lockout.attempts_remaining(conn, "recent@example.com", now=T0) == 2
    assert lockout.attempts_remaining(conn, "ancient@example.com", now=T0) == 3
