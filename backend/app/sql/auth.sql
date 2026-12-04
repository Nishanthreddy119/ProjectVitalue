-- Named queries, loaded by app/db.py.
-- Format: each query starts with "-- name: <query_name>" and runs until the next name.
-- Keeping SQL in .sql files (rather than an ORM) is a deliberate choice recorded in
-- docs/decisions — see the proposal, Section 5.1.

-- name: create_user
INSERT INTO users (email, password_hash, first_name, last_name, display_name, role)
VALUES (:email, :password_hash, :first_name, :last_name, :display_name, :role);

-- name: get_user_by_email
SELECT id, email, password_hash, first_name, last_name, display_name, role,
       is_active, created_at, last_login_at
FROM users
WHERE email = :email;

-- name: get_user_by_id
SELECT id, email, password_hash, first_name, last_name, display_name, role,
       is_active, created_at, last_login_at
FROM users
WHERE id = :id;

-- name: touch_last_login
UPDATE users
SET last_login_at = datetime('now')
WHERE id = :id;

-- name: update_password
UPDATE users
SET password_hash = :password_hash
WHERE id = :id;

-- name: create_password_reset
INSERT INTO password_resets (user_id, token_hash, expires_at)
VALUES (:user_id, :token_hash, datetime('now', :ttl));

-- name: get_active_reset_for_user
-- The most recent unused, unexpired code for this account. Looked up by user rather
-- than by code hash so that failed guesses can be counted against a specific row.
SELECT id, user_id, token_hash, expires_at, used_at, attempts
FROM password_resets
WHERE user_id = :user_id
  AND used_at IS NULL
  AND datetime('now') < expires_at
ORDER BY id DESC
LIMIT 1;

-- name: bump_reset_attempts
UPDATE password_resets
SET attempts = attempts + 1
WHERE id = :id;

-- name: mark_reset_used
UPDATE password_resets
SET used_at = datetime('now')
WHERE id = :id;

-- name: invalidate_user_resets
UPDATE password_resets
SET used_at = datetime('now')
WHERE user_id = :user_id AND used_at IS NULL;

-- name: write_audit
INSERT INTO audit_log (user_id, event, detail)
VALUES (:user_id, :event, :detail);

-- name: recent_audit
SELECT id, user_id, event, detail, created_at
FROM audit_log
ORDER BY id DESC
LIMIT :limit;
