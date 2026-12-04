-- Sprint 1 addendum: three failed sign-ins locks the account for fifteen minutes.
--
-- Keyed on the email string as typed (normalised to lowercase), NOT on a user id,
-- and rows are written for addresses that have no account at all. That is
-- deliberate: if only real accounts could be locked, the lockout response would
-- itself tell an attacker which addresses are registered, which is exactly the
-- enumeration the sign-in endpoint is built to prevent.
--
-- `failures` counts within a rolling window; `last_failure_at` is what lets a
-- stale count expire instead of accumulating across weeks. Timestamps are ISO-8601
-- UTC stored as TEXT, matching how every other time value in this schema is held.

CREATE TABLE IF NOT EXISTS login_attempts (
    email           TEXT PRIMARY KEY,
    failures        INTEGER NOT NULL DEFAULT 0,
    last_failure_at TEXT,
    locked_until    TEXT
);

CREATE INDEX IF NOT EXISTS idx_login_attempts_locked_until
    ON login_attempts (locked_until);
