"""Load data/snapshot/rates.csv into the catalogue tables.

    cd backend
    .\\.venv\\Scripts\\Activate.ps1
    python tools/load_snapshot.py

Run after tools/extract_snapshot.py has produced the snapshot, and after the server
has started once so migrations 004 and 005 have been applied (or run
`python -c "from app import db; db.migrate()"` to apply them without starting it).

Re-running is safe: rates for each hospital in the file are replaced, not appended.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app import catalogue, db                                      # noqa: E402

SNAPSHOT = BACKEND / "data" / "snapshot" / "rates.csv"


def main() -> int:
    applied = db.migrate()
    if applied:
        print(f"Applied migrations: {', '.join(applied)}")

    conn = db.connect()
    try:
        report = catalogue.load_snapshot(
            conn, SNAPSHOT, retrieved_on=date.today().isoformat()
        )
    except catalogue.SnapshotError as exc:
        # The loader refuses partial loads on purpose: a catalogue that is quietly
        # missing rows produces a price comparison that is quietly wrong.
        print(f"\nLoad failed, nothing was changed:\n  {exc}\n")
        return 1
    finally:
        conn.close()

    print(f"\n{report}")

    conn = db.connect()
    print("\nCatalogue now holds:")
    for row in catalogue.list_hospitals(conn):
        print(f"  {row['name']:<45} {row['rate_count']:>3} rates")
    print()
    for row in catalogue.list_payers(conn):
        print(f"  {row['canonical_name']:<45} {row['rate_count']:>3} rates")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
