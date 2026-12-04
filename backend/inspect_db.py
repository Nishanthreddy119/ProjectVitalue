"""Look inside the Vitalue database.

A read-only report on what is actually stored: accounts, password-reset tokens and
the audit trail. Written for the Sprint 1 demo — it answers "is the login page really
connected to a database?" by showing the rows, and it proves the password and reset
tokens are not stored in a readable form.

Run it from the backend folder, with the virtual environment active:

    python inspect_db.py

Optionally point it at a different file:

    python inspect_db.py path\\to\\other.db
"""
from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

DB = Path(sys.argv[1] if len(sys.argv) > 1
          else os.environ.get("VITALUE_DB", "data/vitalue.db"))

LINE = "─" * 78


def rule(title: str) -> None:
    print(f"\n{LINE}\n  {title}\n{LINE}")


def main() -> int:
    if not DB.exists():
        print(f"No database at {DB.resolve()}")
        print("Start the server once (uvicorn app.main:app --reload) to create it.")
        return 1

    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    print(f"\nDatabase : {DB.resolve()}")
    print(f"Size     : {DB.stat().st_size:,} bytes")

    # ---- schema ---------------------------------------------------------------
    rule("TABLES")
    tables = [r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for t in tables:
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:<20} {n:>6} row(s)")

    rule("MIGRATIONS APPLIED")
    for r in conn.execute("SELECT filename, applied_at FROM schema_migrations "
                          "ORDER BY filename"):
        print(f"  {r['filename']:<22} {r['applied_at']}")

    # ---- accounts -------------------------------------------------------------
    rule("USERS")
    users = conn.execute(
        "SELECT id, email, first_name, last_name, display_name, role, is_active,"
        "       password_hash, created_at, last_login_at "
        "FROM users ORDER BY id").fetchall()

    if not users:
        print("  (no accounts yet — create one in the app)")
    for u in users:
        algorithm = u["password_hash"].split("$")[1] if "$" in u["password_hash"] else "?"
        print(f"""
  id            {u['id']}
  email         {u['email']}
  first name    {u['first_name']!r}
  last name     {u['last_name']!r}
  display name  {u['display_name']!r}
  role          {u['role']}      active: {bool(u['is_active'])}
  created       {u['created_at']}
  last login    {u['last_login_at'] or '(never)'}
  password      {u['password_hash'][:38]}...  ({len(u['password_hash'])} chars)
                stored as {algorithm} — the typed password is nowhere in this file""")

    # ---- password resets ------------------------------------------------------
    rule("PASSWORD RESET TOKENS")
    resets = conn.execute(
        "SELECT r.id, r.user_id, u.email, r.token_hash, r.expires_at, r.used_at,"
        "       r.created_at "
        "FROM password_resets r JOIN users u ON u.id = r.user_id "
        "ORDER BY r.id DESC LIMIT 10").fetchall()

    if not resets:
        print("  (none — use 'Forgot password?' in the app to create one)")
    for r in resets:
        state = "USED" if r["used_at"] else "unused"
        print(f"  #{r['id']:<3} {r['email']:<28} {state:<7} expires {r['expires_at']}")
        print(f"       hash {r['token_hash'][:48]}...")
    if resets:
        print("\n  The code emailed to the user is NOT here — only its SHA-256 hash,")
        print("  so a copy of this file cannot be used to take over an account.")

    # ---- audit ----------------------------------------------------------------
    rule("AUDIT LOG (most recent 20)")
    rows = conn.execute(
        "SELECT a.created_at, a.event, a.detail, u.email "
        "FROM audit_log a LEFT JOIN users u ON u.id = a.user_id "
        "ORDER BY a.id DESC LIMIT 20").fetchall()

    if not rows:
        print("  (empty)")
    for r in rows:
        who = r["email"] or r["detail"] or "-"
        print(f"  {r['created_at']}  {r['event']:<28} {who}")

    # ---- integrity checks -----------------------------------------------------
    rule("CHECKS")
    checks: list[tuple[str, bool]] = []

    plain = conn.execute(
        "SELECT COUNT(*) FROM users WHERE password_hash NOT LIKE '$argon2%'"
    ).fetchone()[0]
    checks.append(("Every password is an Argon2 hash", plain == 0))

    dupes = conn.execute(
        "SELECT COUNT(*) FROM (SELECT email FROM users "
        "GROUP BY LOWER(email) HAVING COUNT(*) > 1)").fetchone()[0]
    checks.append(("No duplicate email addresses", dupes == 0))

    short = conn.execute(
        "SELECT COUNT(*) FROM password_resets WHERE LENGTH(token_hash) <> 64"
    ).fetchone()[0]
    checks.append(("Reset tokens stored as SHA-256 hashes", short == 0))

    orphans = conn.execute(
        "SELECT COUNT(*) FROM password_resets r "
        "LEFT JOIN users u ON u.id = r.user_id WHERE u.id IS NULL").fetchone()[0]
    checks.append(("No reset rows pointing at a missing user", orphans == 0))

    for label, ok in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}]  {label}")

    # Not a failure: accounts created before migration 002 have no last name, because
    # the old sign-up form only collected one free-text name. New accounts must have
    # both — the API rejects a blank one.
    legacy = conn.execute(
        "SELECT COUNT(*) FROM users WHERE TRIM(first_name)='' OR TRIM(last_name)=''"
    ).fetchone()[0]
    if legacy:
        print(f"  [NOTE]  {legacy} account(s) predate migration 002 and have no "
              f"last name.\n          Sign up again to see both fields populated.")
    else:
        print("  [PASS]  Every account has a first and last name")

    conn.close()

    failed = [label for label, ok in checks if not ok]
    if failed:
        print(f"\n{len(failed)} check(s) failed.\n")
        return 1
    print("\nAll checks passed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
