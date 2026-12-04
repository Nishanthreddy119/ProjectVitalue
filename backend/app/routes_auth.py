"""Authentication endpoints: sign up, log in, forgot password, reset, me."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status

from . import db, lockout, mailer, security
from .config import settings
from .schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    ResetPasswordRequest,
    SignupRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])

INVALID_CREDENTIALS = "Email or password is incorrect."


def _audit(conn, user_id: int | None, event: str, detail: str | None = None) -> None:
    db.execute(conn, "write_audit",
               {"user_id": user_id, "event": event, "detail": detail})


def _user_out(row: sqlite3.Row) -> UserOut:
    return UserOut(id=row["id"], email=row["email"],
                   first_name=row["first_name"], last_name=row["last_name"],
                   display_name=row["display_name"], role=row["role"])


@router.post("/signup", response_model=TokenResponse,
             status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest, conn: sqlite3.Connection = Depends(db.get_db)):
    problem = security.password_problem(body.password)
    if problem:
        raise HTTPException(422, problem)

    first_name = body.first_name.strip()
    last_name = body.last_name.strip()
    if not first_name:
        raise HTTPException(422, "Enter your first name.")
    if not last_name:
        raise HTTPException(422, "Enter your last name.")

    email = body.email.lower().strip()
    if db.fetch_one(conn, "get_user_by_email", {"email": email}):
        # Deliberately explicit: the sign-up form needs to tell the user the address is
        # already registered. Login and password-reset stay non-committal (see below).
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "An account with that email already exists.")

    db.execute(conn, "create_user", {
        "email": email,
        "password_hash": security.hash_password(body.password),
        "first_name": first_name,
        "last_name": last_name,
        # Kept as the display form of the two names, so screens have one field to show.
        "display_name": f"{first_name} {last_name}",
        "role": "patient",
    })
    user = db.fetch_one(conn, "get_user_by_email", {"email": email})
    _audit(conn, user["id"], "signup")

    token, expires_in = security.create_access_token(user["id"], user["role"])
    return TokenResponse(access_token=token, expires_in=expires_in,
                         user=_user_out(user))


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, conn: sqlite3.Connection = Depends(db.get_db)):
    email = body.email.lower().strip()

    # The lock is tested before the account is looked up and before any password is
    # verified. Checking it later would mean a locked account still accepted the right
    # password, which stops nobody; looking the user up first would mean only real
    # accounts could lock, and the lockout response would then announce which
    # addresses are registered — the thing this endpoint works to hide.
    waiting = lockout.seconds_remaining(conn, email)
    if waiting:
        _audit(conn, None, "login_locked", email)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            lockout.message(waiting))

    user = db.fetch_one(conn, "get_user_by_email", {"email": email})

    if not user or not security.verify_password(body.password, user["password_hash"]):
        locked_for = lockout.record_failure(conn, email)
        _audit(conn, user["id"] if user else None, "login_failed", email)
        if locked_for:
            _audit(conn, user["id"] if user else None, "login_locked", email)
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                lockout.message(locked_for))
        # Same message either way, so the endpoint cannot be used to discover which
        # email addresses are registered.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID_CREDENTIALS)

    # The password was right, so the count goes regardless of what happens next: a
    # disabled account is not a failed guess and should not spend anyone's attempts.
    lockout.clear(conn, email)

    if not user["is_active"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is disabled.")

    db.execute(conn, "touch_last_login", {"id": user["id"]})
    _audit(conn, user["id"], "login")

    token, expires_in = security.create_access_token(user["id"], user["role"])
    return TokenResponse(access_token=token, expires_in=expires_in,
                         user=_user_out(user))


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(body: ForgotPasswordRequest,
                    background: BackgroundTasks,
                    conn: sqlite3.Connection = Depends(db.get_db)):
    email = body.email.lower().strip()
    user = db.fetch_one(conn, "get_user_by_email", {"email": email})

    generic = "If that email is registered, a reset code is on its way."
    if not user:
        _audit(conn, None, "reset_requested_unknown_email", email)
        return MessageResponse(message=generic)

    # Asking again replaces any previous code, so only the newest one works.
    db.execute(conn, "invalidate_user_resets", {"user_id": user["id"]})
    code, code_hash = security.new_reset_code()
    db.execute(conn, "create_password_reset", {
        "user_id": user["id"],
        "token_hash": code_hash,
        "ttl": settings.reset_token_ttl,
    })
    _audit(conn, user["id"], "reset_requested")

    # Sent after the response goes out: SMTP can take a few seconds, and the user
    # should not wait for it. It also keeps the response time the same whether or not
    # the address is registered, so timing cannot be used to enumerate accounts.
    background.add_task(mailer.send_reset_email, email, code)

    # Only when there is no mail account at all — see MessageResponse.
    return MessageResponse(
        message=generic,
        dev_reset_code=None if settings.mail_configured else code,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(body: ResetPasswordRequest,
                   conn: sqlite3.Connection = Depends(db.get_db)):
    problem = security.password_problem(body.new_password)
    if problem:
        raise HTTPException(422, problem)

    invalid = "That code is invalid or has expired. Request a new one."

    email = body.email.lower().strip()
    user = db.fetch_one(conn, "get_user_by_email", {"email": email})
    if not user:
        # Same message as a wrong code, so this endpoint cannot be used to find out
        # which addresses are registered.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, invalid)

    row = db.fetch_one(conn, "get_active_reset_for_user", {"user_id": user["id"]})
    if not row:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, invalid)

    # A six-digit code is guessable if guessing is free, so each attempt is counted
    # and the code is burned once the limit is reached.
    if row["attempts"] >= settings.reset_max_attempts:
        db.execute(conn, "mark_reset_used", {"id": row["id"]})
        _audit(conn, user["id"], "reset_attempts_exceeded")
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            "Too many incorrect codes. Request a new one.")

    if not security.codes_match(body.code.strip(), row["token_hash"]):
        db.execute(conn, "bump_reset_attempts", {"id": row["id"]})
        _audit(conn, user["id"], "reset_code_incorrect")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, invalid)

    db.execute(conn, "update_password", {
        "id": row["user_id"],
        "password_hash": security.hash_password(body.new_password),
    })
    db.execute(conn, "mark_reset_used", {"id": row["id"]})

    # Completing a reset proves control of the mailbox, which is a stronger claim than
    # the password the sign-in lock was protecting. Someone locked out by a stranger's
    # guesses therefore has a way back in that does not involve waiting.
    lockout.clear(conn, email)
    _audit(conn, row["user_id"], "password_reset")

    return MessageResponse(message="Password updated. You can now sign in.")


@router.get("/me", response_model=UserOut)
def me(authorization: str | None = Header(default=None),
       conn: sqlite3.Connection = Depends(db.get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in.")

    payload = security.decode_access_token(authorization.split(" ", 1)[1])
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            "Your session has expired. Please sign in again.")

    user = db.fetch_one(conn, "get_user_by_id", {"id": int(payload["sub"])})
    if not user or not user["is_active"]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not available.")
    return _user_out(user)
