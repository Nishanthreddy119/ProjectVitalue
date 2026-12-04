-- 003_reset_attempts.sql — count guesses against a reset code.
--
-- Reset codes became six digits so they can be typed from an email. A six-digit code
-- is guessable online if guessing is unlimited, so every failed attempt is counted
-- against the row and the code is refused once the limit is reached
-- (VITALUE_RESET_MAX_ATTEMPTS, default 5).

ALTER TABLE password_resets ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0;
