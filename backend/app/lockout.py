"""Three failed sign-ins, then fifteen minutes out.

The whole policy lives here rather than inside the sign-in route, so that it can be
tested without a request, a password hash or a user row, and so that the numbers are
stated once in one place.

Three decisions worth recording, because each one is a trade-off rather than an
obvious choice:

**Any email string is tracked, registered or not.** If only real accounts could be
locked, the lockout response would leak which addresses exist — the precise thing the
sign-in endpoint goes to some trouble to hide. Tracking every address costs a row and
keeps the two responses indistinguishable in kind.

**The count expires, the lock does not.** Three wrong passwords spread over three
weeks are a forgetful human, not an attack, so a failure older than the window starts
the count again. Once the lock is set it runs its full fifteen minutes.

**A locked account stays locked even when the right password arrives.** Otherwise the
lock would only ever stop an attacker who had already failed — which is to say, it
would not stop one. The check therefore runs before the password is verified, and the
password is not verified at all while the lock holds.

The cost of this design is real and should be stated in the paper: anyone who knows a
user's email address can lock that user out for fifteen minutes by typing a wrong
password three times. That is the accepted price of a per-account limit, and it is why
the window is short and self-healing rather than permanent.
"""
from __future__ import annotations

import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone

#: Failures permitted inside one window before the account locks.
#: Mirrors VITALUE_RESET_MAX_ATTEMPTS, which governs guesses against a reset code.
MAX_FAILURES = int(os.getenv("VITALUE_LOGIN_MAX_ATTEMPTS", "3"))

#: How long the account stays locked once it trips.
LOCKOUT = timedelta(minutes=int(os.getenv("VITALUE_LOGIN_LOCKOUT_MINUTES", "15")))

#: Failures older than this no longer count toward the limit.
WINDOW = LOCKOUT


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _write(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _read(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def normalise(email: str | None) -> str:
    """Addresses differing only in case or padding are the same account here."""
    return (email or "").strip().lower()


def _row(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT failures, last_failure_at, locked_until FROM login_attempts "
        "WHERE email = ?",
        (email,),
    ).fetchone()


def seconds_remaining(
    conn: sqlite3.Connection, email: str, now: datetime | None = None
) -> int:
    """Seconds this address must wait, or 0 if it may attempt a sign-in.

    Rounded up, so a caller that reports it never tells the user to retry at a moment
    the lock is still holding.
    """
    now = now or _now()
    row = _row(conn, normalise(email))
    if row is None:
        return 0
    until = _read(row["locked_until"])
    if until is None or until <= now:
        return 0
    return max(1, int(-(-(until - now).total_seconds() // 1)))


def record_failure(
    conn: sqlite3.Connection, email: str, now: datetime | None = None
) -> int:
    """Count one failed attempt. Returns the seconds locked, or 0 if attempts remain."""
    now = now or _now()
    key = normalise(email)
    row = _row(conn, key)

    failures = 1
    if row is not None:
        last = _read(row["last_failure_at"])
        if last is not None and now - last <= WINDOW:
            failures = int(row["failures"]) + 1

    locked_until = now + LOCKOUT if failures >= MAX_FAILURES else None
    conn.execute(
        "INSERT INTO login_attempts (email, failures, last_failure_at, locked_until) "
        "VALUES (?, ?, ?, ?) "
        "ON CONFLICT(email) DO UPDATE SET "
        "  failures = excluded.failures, "
        "  last_failure_at = excluded.last_failure_at, "
        "  locked_until = excluded.locked_until",
        (key, failures, _write(now), _write(locked_until) if locked_until else None),
    )
    conn.commit()
    return int(LOCKOUT.total_seconds()) if locked_until else 0


def attempts_remaining(
    conn: sqlite3.Connection, email: str, now: datetime | None = None
) -> int:
    """How many tries are left before the lock. For messages, not for decisions."""
    now = now or _now()
    row = _row(conn, normalise(email))
    if row is None:
        return MAX_FAILURES
    last = _read(row["last_failure_at"])
    if last is None or now - last > WINDOW:
        return MAX_FAILURES
    return max(0, MAX_FAILURES - int(row["failures"]))


def message(seconds: int) -> str:
    """The sentence shown to a locked-out user.

    Phrased like the reset limiter's "Too many incorrect codes. Request a new one.",
    and rounded up to whole minutes so it never tells someone to come back before the
    lock has actually lifted.
    """
    minutes = max(1, math.ceil(seconds / 60))
    unit = "minute" if minutes == 1 else "minutes"
    return f"Too many sign-in attempts. Try again in {minutes} {unit}."


def clear(conn: sqlite3.Connection, email: str) -> None:
    """Forget this address: a successful sign-in, or a completed password reset.

    A reset clears the lock because completing it proves control of the mailbox, which
    is a stronger claim than the password the lock was protecting.
    """
    conn.execute("DELETE FROM login_attempts WHERE email = ?", (normalise(email),))
    conn.commit()


def purge(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """Drop rows that no longer hold a lock or a live count. Housekeeping only."""
    now = now or _now()
    cutoff = _write(now - max(LOCKOUT, WINDOW))
    cursor = conn.execute(
        "DELETE FROM login_attempts "
        "WHERE (locked_until IS NULL OR locked_until <= ?) "
        "  AND (last_failure_at IS NULL OR last_failure_at <= ?)",
        (_write(now), cutoff),
    )
    conn.commit()
    return cursor.rowcount
