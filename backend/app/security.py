"""Password hashing, reset codes and JWTs.

Argon2id for passwords (the current OWASP recommendation).

Reset codes are six digits, which is only a million possibilities — small enough that
a plain SHA-256 of the code could be reversed instantly from a stolen database by
hashing all million. So codes are stored as an HMAC keyed with the server secret: the
key is not in the database, so the stored value cannot be matched back to a code
without also compromising the server's environment. The short expiry and the
per-request attempt limit in routes_auth.py close the online guessing route.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from .config import settings

_hasher = PasswordHasher()


# ---------- passwords -------------------------------------------------------------

def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, InvalidHashError, Exception):
        return False


def password_problem(password: str) -> str | None:
    """Return a human-readable problem, or None if the password is acceptable."""
    if len(password) < settings.min_password_length:
        return f"Password must be at least {settings.min_password_length} characters."
    if password.isdigit() or password.isalpha():
        return "Password must mix letters with numbers or symbols."
    return None


# ---------- reset codes -----------------------------------------------------------

CODE_DIGITS = 6


def new_reset_code() -> tuple[str, str]:
    """Return (code_to_email, code_hash_to_store).

    secrets.randbelow is used rather than random.randint — the latter is a Mersenne
    Twister and its output is predictable from previous values.
    """
    code = f"{secrets.randbelow(10 ** CODE_DIGITS):0{CODE_DIGITS}d}"
    return code, hash_reset_code(code)


def hash_reset_code(code: str) -> str:
    """Keyed hash. The key lives in the environment, not the database."""
    return hmac.new(
        settings.jwt_secret.encode(), code.encode(), hashlib.sha256
    ).hexdigest()


def codes_match(submitted: str, stored_hash: str) -> bool:
    """Constant-time comparison, so response timing leaks nothing about the code."""
    return hmac.compare_digest(hash_reset_code(submitted), stored_hash)


# ---------- JWT -------------------------------------------------------------------

def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    """Return (token, expires_in_seconds)."""
    expires = timedelta(minutes=settings.access_token_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + expires).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(expires.total_seconds())


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError:
        return None
