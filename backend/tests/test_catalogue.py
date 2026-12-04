"""Tests for the catalogue: migration, loader and queries — K2 and K3.

The loader's contract is that it either loads everything or fails loudly. Most of
these tests are about the failing, because that is the behaviour that protects the
numbers.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app import catalogue
from app.catalogue import SnapshotError

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "rates_sample.csv"


# ------------------------------------------------------------------ migration --

def test_migration_creates_the_catalogue_tables(conn):
    names = {row["name"] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    assert {"hospitals", "payers", "networks", "procedures",
            "procedure_aliases", "rates", "plans"} <= names


def test_migration_seeds_the_procedures(conn):
    codes = {row["code"] for row in conn.execute("SELECT code FROM procedures")}
    assert {"70450", "70553", "71046", "71250",
            "72148", "73721", "74177", "76700", "77067"} == codes


def test_migration_seeds_the_preset_plans(conn):
    plans = catalogue.list_plans(conn)
    assert {p["slug"] for p in plans} == {
        "high-deductible", "standard-ppo", "low-deductible"
    }


def test_migration_is_idempotent(conn):
    """Applying twice must not duplicate the seeds or raise."""
    from app import db
    db.migrate()                        # second application must be a no-op
    count = conn.execute("SELECT COUNT(*) FROM procedures").fetchone()[0]
    assert count == 9


def test_rates_are_unique_per_hospital_payer_procedure(loaded):
    """The constraint that stops a reload from doubling the catalogue."""
    with pytest.raises(sqlite3.IntegrityError):
        loaded.execute(
            "INSERT INTO rates (hospital_id, payer_id, procedure_id, rate_low, "
            "rate_high, raw_payer_name, source_file, setting) "
            "SELECT hospital_id, payer_id, procedure_id, rate_low, rate_high, "
            "raw_payer_name, source_file, setting FROM rates LIMIT 1"
        )


def test_foreign_keys_are_enforced(loaded):
    with pytest.raises(sqlite3.IntegrityError):
        loaded.execute(
            "INSERT INTO rates (hospital_id, payer_id, procedure_id, rate_low, "
            "rate_high, raw_payer_name, source_file) "
            "VALUES (99999, 1, 1, '10.00', '10.00', 'x', 'y')"
        )


# --------------------------------------------------------------------- loader --

def test_load_reports_what_it_did(conn):
    report = catalogue.load_snapshot(conn, FIXTURE, retrieved_on="2026-11-03")
    assert report.hospitals == 3
    assert report.rates == 9
    assert "3 hospitals" in str(report)


def test_loading_twice_replaces_rather_than_duplicates(conn):
    catalogue.load_snapshot(conn, FIXTURE, retrieved_on="2026-11-03")
    catalogue.load_snapshot(conn, FIXTURE, retrieved_on="2026-11-03")
    total = conn.execute("SELECT COUNT(*) FROM rates").fetchone()[0]
    assert total == 9


def test_raw_payer_name_is_preserved_as_evidence(loaded):
    rows = catalogue.rates_for(loaded, "73721", "bcbs")
    raw = {r["raw_payer_name"] for r in rows}
    # Three different spellings in the file, one canonical payer in the database.
    assert raw == {"BCBS BCS", "BLUE CROSS PPO", "BCBSIL"}


def test_missing_snapshot_file_is_a_clear_error(conn, tmp_path):
    with pytest.raises(SnapshotError, match="extract_snapshot"):
        catalogue.load_snapshot(conn, tmp_path / "nope.csv")


def _write(tmp_path: Path, rows: str) -> Path:
    header = ("hospital_slug,hospital_name,health_system,city,procedure_code,"
              "payer_slug,payer_name,setting,rate_low,rate_high,plan_count,"
              "raw_payer_name,raw_plan_name,source_file\n")
    path = tmp_path / "bad.csv"
    path.write_text(header + rows, encoding="utf-8")
    return path


def test_unknown_procedure_code_stops_the_load(conn, tmp_path):
    bad = _write(tmp_path, "h,H,S,C,99999,bcbs,BCBS,outpatient,1,2,1,BCBS,,f.json\n")
    with pytest.raises(SnapshotError, match="99999"):
        catalogue.load_snapshot(conn, bad)


def test_inverted_rate_range_stops_the_load(conn, tmp_path):
    bad = _write(tmp_path, "h,H,S,C,73721,bcbs,BCBS,outpatient,900,100,1,BCBS,,f.json\n")
    with pytest.raises(SnapshotError, match="above rate_high"):
        catalogue.load_snapshot(conn, bad)


def test_negative_rate_stops_the_load(conn, tmp_path):
    bad = _write(tmp_path, "h,H,S,C,73721,bcbs,BCBS,outpatient,-5,100,1,BCBS,,f.json\n")
    with pytest.raises(SnapshotError, match="negative"):
        catalogue.load_snapshot(conn, bad)


def test_non_numeric_rate_stops_the_load(conn, tmp_path):
    bad = _write(tmp_path, "h,H,S,C,73721,bcbs,BCBS,outpatient,N/A,100,1,BCBS,,f.json\n")
    with pytest.raises(SnapshotError, match="not a number"):
        catalogue.load_snapshot(conn, bad)


def test_blank_hospital_slug_stops_the_load(conn, tmp_path):
    bad = _write(tmp_path, ",H,S,C,73721,bcbs,BCBS,outpatient,1,2,1,BCBS,,f.json\n")
    with pytest.raises(SnapshotError, match="hospital_slug"):
        catalogue.load_snapshot(conn, bad)


def test_empty_snapshot_stops_the_load(conn, tmp_path):
    with pytest.raises(SnapshotError, match="no rows"):
        catalogue.load_snapshot(conn, _write(tmp_path, ""))


def test_payer_slug_is_recovered_when_absent(conn, tmp_path):
    """A hand-edited snapshot without payer_slug still loads, via canonicalization."""
    bad = _write(tmp_path, "h,H,S,C,73721,,,outpatient,100,200,1,BCBS BCS,,f.json\n")
    catalogue.load_snapshot(conn, bad)
    rows = catalogue.rates_for(conn, "73721", "bcbs", "h")
    assert len(rows) == 1


# -------------------------------------------------------------------- queries --

def test_list_hospitals_counts_rates(loaded):
    rows = catalogue.list_hospitals(loaded)
    assert len(rows) == 3
    by_slug = {r["slug"]: r for r in rows}
    assert by_slug["alpha-general"]["rate_count"] == 4
    assert by_slug["alpha-general"]["mrf_retrieved_on"] == "2026-11-03"


def test_list_procedures_counts_hospitals_that_publish_them(loaded):
    by_code = {r["code"]: r for r in catalogue.list_procedures(loaded)}
    assert by_code["73721"]["hospital_count"] == 3
    assert by_code["77067"]["hospital_count"] == 1
    assert by_code["72148"]["hospital_count"] == 0      # in the catalogue, unpriced
    assert by_code["73721"]["plain_name"] == "MRI of the knee"


def test_list_payers_excludes_rental_networks(loaded):
    slugs = {p["slug"] for p in catalogue.list_payers(loaded)}
    assert slugs == {"bcbs", "aetna"}
    assert "multiplan" not in slugs
    assert "healthlink" not in slugs


def test_rates_for_returns_one_row_per_hospital_ordered_by_price(loaded):
    rows = catalogue.rates_for(loaded, "73721", "bcbs")
    assert [r["hospital_slug"] for r in rows] == [
        "beta-medical", "alpha-general", "gamma-hospital"
    ]
    assert rows[0]["rate_low"] == "900.00"


def test_rates_for_can_narrow_to_one_hospital(loaded):
    rows = catalogue.rates_for(loaded, "73721", "bcbs", "gamma-hospital")
    assert len(rows) == 1
    assert rows[0]["rate_high"] == "2600.00"


def test_rates_for_returns_nothing_for_an_unpublished_pair(loaded):
    assert catalogue.rates_for(loaded, "72148", "bcbs") == []


# ---------------------------------------------------------------- aliases ------

def test_aliases_are_seeded_in_sql_not_code(conn):
    """A1 requires the alias table to live in a migration. This asserts it is there
    and reachable, which is what makes it reviewable and shippable without a build."""
    count = conn.execute("SELECT COUNT(*) FROM procedure_aliases").fetchone()[0]
    assert count >= 40


def test_list_procedures_returns_aliases_for_offline_matching(loaded):
    by_code = {r["code"]: r for r in catalogue.list_procedures(loaded)}
    assert "mri on my knee" in by_code["73721"]["aliases"]
    assert "scan of my head" in by_code["70450"]["aliases"]
    assert "mammogram" in by_code["77067"]["aliases"]
    assert "alias_list" not in by_code["73721"]


def test_every_procedure_has_at_least_one_alias(loaded):
    for row in catalogue.list_procedures(loaded):
        assert row["aliases"], row["code"]
