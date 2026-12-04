"""The knowledge layer: loading the curated snapshot, and reading it back.

Everything here is ordinary SQL against the tables in 004_catalogue.sql. It is kept
separate from the API routes so the loader can be tested without HTTP and the queries
can be tested without a web client.

The loader is deliberately strict. A snapshot row that references an unknown procedure
code, or carries an unrecognised payer, or has a low rate above its high rate, stops
the load with an error naming the row. The alternative — skipping bad rows — produces
a database that looks fine and is quietly wrong, which for a price comparison is the
worst possible failure: the user is shown three hospitals and told one is cheapest,
having never been told that a fourth row was discarded.
"""
from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .payers import ALL_PAYERS, canonicalize


class SnapshotError(ValueError):
    """The snapshot cannot be loaded as written."""


@dataclass
class LoadReport:
    hospitals: int = 0
    payers: int = 0
    rates: int = 0
    skipped: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return (f"{self.hospitals} hospitals, {self.payers} payers, "
                f"{self.rates} rates loaded")


def _decimal(value: str, row_number: int, column: str) -> Decimal:
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise SnapshotError(
            f"Row {row_number}: {column} is not a number ({value!r})."
        ) from exc
    if amount < 0:
        raise SnapshotError(f"Row {row_number}: {column} is negative ({value!r}).")
    return amount


def seed_payers(conn: sqlite3.Connection) -> int:
    """Insert the canonical payer vocabulary. Idempotent."""
    before = conn.execute("SELECT COUNT(*) FROM payers").fetchone()[0]
    conn.executemany(
        "INSERT OR IGNORE INTO payers (slug, canonical_name, payer_type) "
        "VALUES (?, ?, ?)",
        [(p.slug, p.canonical_name, p.payer_type) for p in ALL_PAYERS],
    )
    return conn.execute("SELECT COUNT(*) FROM payers").fetchone()[0] - before


def load_snapshot(conn: sqlite3.Connection, csv_path: str | Path,
                  retrieved_on: str = "") -> LoadReport:
    """Load data/snapshot/rates.csv into the catalogue tables.

    Re-running replaces the rates for the hospitals in the file rather than appending,
    so a corrected snapshot can be loaded over an old one without a stale row
    surviving underneath it.
    """
    path = Path(csv_path)
    if not path.exists():
        raise SnapshotError(
            f"No snapshot at {path}. Run tools/extract_snapshot.py first."
        )

    report = LoadReport()
    conn.execute("PRAGMA foreign_keys = ON")
    report.payers = seed_payers(conn)

    procedures = {
        row["code"]: row["id"]
        for row in conn.execute("SELECT id, code FROM procedures")
    }
    if not procedures:
        raise SnapshotError(
            "No procedures in the database. Migration 005 has not been applied."
        )

    payer_ids = {
        row["slug"]: row["id"]
        for row in conn.execute("SELECT id, slug FROM payers")
    }

    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))

    if not rows:
        raise SnapshotError(f"{path} has a header but no rows.")

    seen_hospitals: dict[str, int] = {}

    for index, row in enumerate(rows, start=2):          # row 1 is the header
        slug = (row.get("hospital_slug") or "").strip()
        if not slug:
            raise SnapshotError(f"Row {index}: hospital_slug is blank.")

        if slug not in seen_hospitals:
            conn.execute(
                """
                INSERT INTO hospitals
                    (slug, name, health_system, city, state,
                     mrf_url, mrf_format, mrf_retrieved_on, mrf_version)
                VALUES (?, ?, ?, ?, 'IL', ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    name = excluded.name,
                    health_system = excluded.health_system,
                    city = excluded.city,
                    mrf_url = excluded.mrf_url,
                    mrf_retrieved_on = excluded.mrf_retrieved_on
                """,
                (
                    slug,
                    (row.get("hospital_name") or slug).strip(),
                    (row.get("health_system") or "").strip(),
                    (row.get("city") or "").strip(),
                    # Prefer the full published URL; fall back to the bare file
                    # name for a hand-written snapshot that lacks the column.
                    (row.get("mrf_url") or row.get("source_file") or "").strip(),
                    "csv" if (row.get("source_file") or "").endswith(".csv") else "json",
                    retrieved_on or (row.get("retrieved_on") or "").strip() or "unknown",
                    (row.get("mrf_version") or "").strip() or None,
                ),
            )
            hospital_id = conn.execute(
                "SELECT id FROM hospitals WHERE slug = ?", (slug,)
            ).fetchone()["id"]
            seen_hospitals[slug] = hospital_id
            # Replace rather than accumulate — see the docstring.
            conn.execute("DELETE FROM rates WHERE hospital_id = ?", (hospital_id,))
            report.hospitals += 1

        code = (row.get("procedure_code") or "").strip()
        if code not in procedures:
            raise SnapshotError(
                f"Row {index}: procedure code {code!r} is not in the procedures "
                f"table. Add it to migrations/005_procedures_seed.sql, or remove the "
                f"row from the snapshot."
            )

        raw_payer = (row.get("raw_payer_name") or row.get("payer_name") or "").strip()
        payer_slug = (row.get("payer_slug") or "").strip()
        if not payer_slug:
            # Canonicalize here as a fallback, so a hand-edited snapshot still loads.
            payer_slug = canonicalize(raw_payer).slug
        if payer_slug not in payer_ids:
            raise SnapshotError(
                f"Row {index}: payer {payer_slug!r} is not a known canonical payer."
            )

        low = _decimal(row.get("rate_low", ""), index, "rate_low")
        high = _decimal(row.get("rate_high", ""), index, "rate_high")
        if low > high:
            raise SnapshotError(
                f"Row {index}: rate_low ({low}) is above rate_high ({high})."
            )

        setting = (row.get("setting") or "outpatient").strip().lower()
        if setting not in {"inpatient", "outpatient", "both"}:
            setting = "outpatient"

        conn.execute(
            """
            INSERT INTO rates
                (hospital_id, payer_id, procedure_id, rate_low, rate_high,
                 plan_count, setting, raw_payer_name, raw_plan_name, source_file)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(hospital_id, payer_id, procedure_id, setting) DO UPDATE SET
                rate_low = excluded.rate_low,
                rate_high = excluded.rate_high,
                plan_count = excluded.plan_count
            """,
            (
                seen_hospitals[slug],
                payer_ids[payer_slug],
                procedures[code],
                f"{low:.2f}",
                f"{high:.2f}",
                int(row.get("plan_count") or 1),
                setting,
                raw_payer,
                (row.get("raw_plan_name") or "").strip() or None,
                (row.get("source_file") or "").strip(),
            ),
        )
        report.rates += 1

    conn.commit()
    return report


# ------------------------------------------------------------------- queries ----

def list_hospitals(conn: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in conn.execute(
        """
        SELECT h.slug, h.name, h.health_system, h.city, h.state,
               h.mrf_url, h.mrf_retrieved_on,
               COUNT(r.id) AS rate_count
        FROM hospitals h
        LEFT JOIN rates r ON r.hospital_id = h.id
        GROUP BY h.id
        ORDER BY h.name
        """
    )]


def list_procedures(conn: sqlite3.Connection) -> list[dict]:
    rows = [dict(row) for row in conn.execute(
        """
        SELECT p.code, p.code_type, p.name, p.plain_name, p.modality,
               p.body_part, p.contrast,
               COUNT(DISTINCT r.hospital_id) AS hospital_count,
               (SELECT GROUP_CONCAT(a.alias, '|')
                  FROM procedure_aliases a
                 WHERE a.procedure_id = p.id) AS alias_list
        FROM procedures p
        LEFT JOIN rates r ON r.procedure_id = p.id
        GROUP BY p.id
        ORDER BY p.modality, p.code
        """
    )]
    # The aliases are sent to the client so free-text matching can happen on the
    # device, with no round trip per keystroke. They are seeded in SQL rather than
    # held in code (migration 006) because they are the fallback behaviour when the
    # language model is unavailable, not a convenience.
    for row in rows:
        raw = row.pop("alias_list", None)
        row["aliases"] = raw.split("|") if raw else []
    return rows


def list_payers(conn: sqlite3.Connection) -> list[dict]:
    """Insurers a user can pick. Rental networks are excluded deliberately —
    they are not something anyone is insured by."""
    return [dict(row) for row in conn.execute(
        """
        SELECT pa.slug, pa.canonical_name, pa.payer_type,
               COUNT(r.id) AS rate_count
        FROM payers pa
        JOIN rates r ON r.payer_id = pa.id
        WHERE pa.payer_type != 'rental_network'
        GROUP BY pa.id
        ORDER BY pa.canonical_name
        """
    )]


def list_plans(conn: sqlite3.Connection) -> list[dict]:
    return [dict(row) for row in conn.execute(
        "SELECT slug, name, description, deductible, coinsurance_rate, oop_max, copay "
        "FROM plans WHERE is_preset = 1 ORDER BY CAST(deductible AS REAL) DESC"
    )]


def rates_for(conn: sqlite3.Connection, procedure_code: str, payer_slug: str,
              hospital_slug: str | None = None) -> list[dict]:
    """Every published rate for a procedure and insurer, one row per hospital."""
    sql = """
        SELECT h.slug AS hospital_slug, h.name AS hospital_name,
               h.health_system, h.city,
               pa.slug AS payer_slug, pa.canonical_name AS payer_name,
               p.code AS procedure_code, p.name AS procedure_name,
               p.plain_name, p.modality,
               r.rate_low, r.rate_high, r.plan_count, r.setting,
               r.raw_payer_name, r.source_file, h.mrf_url, h.mrf_retrieved_on
        FROM rates r
        JOIN hospitals  h  ON h.id  = r.hospital_id
        JOIN payers     pa ON pa.id = r.payer_id
        JOIN procedures p  ON p.id  = r.procedure_id
        WHERE p.code = ? AND pa.slug = ?
    """
    params: list[object] = [procedure_code, payer_slug]
    if hospital_slug:
        sql += " AND h.slug = ?"
        params.append(hospital_slug)
    sql += " ORDER BY CAST(r.rate_low AS REAL)"
    return [dict(row) for row in conn.execute(sql, params)]
