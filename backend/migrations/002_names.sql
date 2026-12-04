-- 002_names.sql — first and last name are required on every account.
--
-- Sprint 1 originally took an optional free-text display name. Feedback during the
-- first demo asked for a real first and last name, both required. Rather than editing
-- 001, which has already run, this adds the columns and backfills from the old field.
--
-- SQLite cannot add a NOT NULL column without a default, so the columns default to ''
-- at the storage layer and the API enforces non-empty at the boundary (schemas.py).

ALTER TABLE users ADD COLUMN first_name TEXT NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN last_name  TEXT NOT NULL DEFAULT '';

-- Existing accounts: keep whatever name they gave as the first name.
UPDATE users
SET first_name = COALESCE(display_name, '')
WHERE first_name = '';
