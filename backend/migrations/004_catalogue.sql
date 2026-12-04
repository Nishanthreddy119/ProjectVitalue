-- 004_catalogue.sql — the knowledge layer.
--
-- Sprint 1 stored people. This stores what the application knows about the world:
-- hospitals, insurers, procedures, and the negotiated rates that connect them.
--
-- Three decisions here are consequences of what the real files turned out to contain,
-- and each one is recorded in chicagoland-data-inventory.md:
--
-- 1. `payers` and `networks` are separate tables. HealthLink, First Health, The
--    Alliance and MultiPlan/PHCS appear in the files alongside Aetna and Cigna, but
--    they are rental PPO networks that insurers lease access to, not insurers. A
--    single flat payer string cannot represent that and will mislead a user who sees
--    "HealthLink" offered as their insurance.
--
-- 2. `rates` keeps `raw_payer_name` next to the canonical foreign key. The raw string
--    in the file is evidence. Discarding it at load time would make a disputed rate
--    impossible to trace back, and the normalization step impossible to audit.
--
-- 3. Money is stored as TEXT holding a decimal string, not REAL. SQLite's REAL is an
--    IEEE double, which cannot represent most cent values exactly; rates would drift
--    on a round trip and the engine's Decimal arithmetic would be undermined at the
--    storage layer. TEXT round-trips into Decimal exactly.

PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------- hospitals --
CREATE TABLE IF NOT EXISTS hospitals (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    slug              TEXT    NOT NULL UNIQUE,
    name              TEXT    NOT NULL,
    health_system     TEXT    NOT NULL,
    city              TEXT    NOT NULL,
    state             TEXT    NOT NULL DEFAULT 'IL',
    -- Provenance. Every rate in this database must be traceable to a published file.
    mrf_url           TEXT    NOT NULL,
    mrf_format        TEXT    NOT NULL CHECK (mrf_format IN ('json', 'csv')),
    mrf_retrieved_on  TEXT    NOT NULL,
    mrf_version       TEXT,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- -------------------------------------------------------------------- payers --
CREATE TABLE IF NOT EXISTS payers (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    slug           TEXT    NOT NULL UNIQUE,
    canonical_name TEXT    NOT NULL UNIQUE,
    payer_type     TEXT    NOT NULL DEFAULT 'commercial'
                   CHECK (payer_type IN ('commercial', 'medicare_advantage',
                                         'medicaid', 'rental_network')),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Rental and leased networks, kept apart from insurers. Linked to the payer that
-- leases them where that relationship is known, and left null where it is not.
CREATE TABLE IF NOT EXISTS networks (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    slug          TEXT    NOT NULL UNIQUE,
    name          TEXT    NOT NULL,
    leased_by_id  INTEGER REFERENCES payers(id) ON DELETE SET NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ---------------------------------------------------------------- procedures --
CREATE TABLE IF NOT EXISTS procedures (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT    NOT NULL,
    code_type   TEXT    NOT NULL DEFAULT 'CPT'
                CHECK (code_type IN ('CPT', 'HCPCS', 'DRG')),
    name        TEXT    NOT NULL,          -- the clinical description
    plain_name  TEXT    NOT NULL,          -- how a patient would say it
    modality    TEXT    NOT NULL,          -- MRI, CT, X-ray, Ultrasound, Mammography
    body_part   TEXT,
    contrast    TEXT    CHECK (contrast IN ('with', 'without', 'both', NULL)),
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (code, code_type)
);

-- Free-text aliases used by search before any model is involved. Seeded in Sprint 3,
-- created here so the catalogue schema is complete in one migration.
CREATE TABLE IF NOT EXISTS procedure_aliases (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    procedure_id INTEGER NOT NULL REFERENCES procedures(id) ON DELETE CASCADE,
    alias        TEXT    NOT NULL,
    UNIQUE (procedure_id, alias)
);

-- --------------------------------------------------------------------- rates --
-- One row per hospital × payer × procedure. Where a payer publishes several plan
-- variants for the same procedure, the spread is collapsed into low/high at load
-- time and `plan_count` records how many rates were behind it — that spread is what
-- the estimate presents as a range rather than a false point value.
CREATE TABLE IF NOT EXISTS rates (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id     INTEGER NOT NULL REFERENCES hospitals(id)  ON DELETE CASCADE,
    payer_id        INTEGER NOT NULL REFERENCES payers(id)     ON DELETE CASCADE,
    procedure_id    INTEGER NOT NULL REFERENCES procedures(id) ON DELETE CASCADE,
    network_id      INTEGER          REFERENCES networks(id)   ON DELETE SET NULL,
    rate_low        TEXT    NOT NULL,
    rate_high       TEXT    NOT NULL,
    plan_count      INTEGER NOT NULL DEFAULT 1,
    setting         TEXT    NOT NULL DEFAULT 'outpatient'
                    CHECK (setting IN ('inpatient', 'outpatient', 'both')),
    -- Evidence, kept deliberately.
    raw_payer_name  TEXT    NOT NULL,
    raw_plan_name   TEXT,
    source_file     TEXT    NOT NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (hospital_id, payer_id, procedure_id, setting)
);

CREATE INDEX IF NOT EXISTS idx_rates_lookup
    ON rates (procedure_id, payer_id, hospital_id);

-- --------------------------------------------------------------------- plans --
-- Preset benefit designs offered on the plan-entry screen, so a user who does not
-- know their deductible can still get a usable estimate. Figures are illustrative
-- and are labelled as such in the app; a user's own numbers always override them.
CREATE TABLE IF NOT EXISTS plans (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    slug             TEXT    NOT NULL UNIQUE,
    name             TEXT    NOT NULL,
    description      TEXT    NOT NULL,
    deductible       TEXT    NOT NULL,
    coinsurance_rate TEXT    NOT NULL,
    oop_max          TEXT    NOT NULL,
    copay            TEXT,
    is_preset        INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);

INSERT OR IGNORE INTO plans
    (slug, name, description, deductible, coinsurance_rate, oop_max, copay)
VALUES
    ('high-deductible',
     'High-deductible plan',
     'A typical HDHP: a large deductible to clear before the plan shares any cost.',
     '3200', '0.20', '7500', NULL),
    ('standard-ppo',
     'Standard PPO',
     'A mid-range employer PPO with a moderate deductible and 20% coinsurance.',
     '1500', '0.20', '5000', NULL),
    ('low-deductible',
     'Low-deductible plan',
     'A richer plan: a small deductible and a lower share of the remainder.',
     '500',  '0.10', '3000', NULL);
