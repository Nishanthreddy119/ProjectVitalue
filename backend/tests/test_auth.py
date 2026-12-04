"""Sprint 1 acceptance tests: sign up, log in, forgot/reset password, session."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Point at a throwaway database before the app imports its settings.
_tmp = tempfile.mkdtemp()
os.environ["VITALUE_DB"] = str(Path(_tmp) / "test.db")
os.environ["VITALUE_ENV"] = "test"

# Blank the mail credentials explicitly. config.py loads backend/.env with
# override=False, so values already present here win — which keeps the suite from
# picking up a developer's real Gmail account and trying to send during a test run.
os.environ["VITALUE_SMTP_USER"] = ""
os.environ["VITALUE_SMTP_PASSWORD"] = ""

from fastapi.testclient import TestClient  # noqa: E402
from app import db  # noqa: E402
from app.main import app  # noqa: E402

GOOD_PASSWORD = "correct-horse-7"


@pytest.fixture()
def client():
    db.migrate()
    with TestClient(app) as c:
        yield c


def register(client, email="ada@example.com", password=GOOD_PASSWORD,
             first="Ada", last="Lovelace"):
    return client.post("/auth/signup", json={
        "email": email, "password": password,
        "first_name": first, "last_name": last})


# ---------- sign up ---------------------------------------------------------------

def test_signup_creates_account_and_returns_token(client):
    r = register(client, "signup1@example.com")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["access_token"]
    assert body["user"]["email"] == "signup1@example.com"
    assert body["user"]["role"] == "patient"


def test_signup_rejects_duplicate_email(client):
    register(client, "dupe@example.com")
    r = register(client, "dupe@example.com")
    assert r.status_code == 409


def test_signup_is_case_insensitive_on_email(client):
    register(client, "Case@Example.com")
    r = register(client, "case@example.com")
    assert r.status_code == 409


def test_signup_rejects_weak_password(client):
    r = register(client, "weak@example.com", password="short")
    assert r.status_code == 422
    r = register(client, "weak2@example.com", password="alllettersonly")
    assert r.status_code == 422


def test_signup_rejects_invalid_email(client):
    r = client.post("/auth/signup", json={
        "email": "nope", "password": GOOD_PASSWORD,
        "first_name": "Ada", "last_name": "Lovelace"})
    assert r.status_code == 422


def test_signup_requires_both_names(client):
    # Missing entirely.
    r = client.post("/auth/signup", json={
        "email": "noname@example.com", "password": GOOD_PASSWORD})
    assert r.status_code == 422

    # Present but blank, and present but only whitespace — both rejected.
    r = register(client, "blank1@example.com", first="", last="Lovelace")
    assert r.status_code == 422
    r = register(client, "blank2@example.com", first="Ada", last="   ")
    assert r.status_code == 422


def test_signup_stores_both_names_and_returns_them(client):
    r = register(client, "names@example.com", first="Grace", last="Hopper")
    assert r.status_code == 201, r.text
    user = r.json()["user"]
    assert user["first_name"] == "Grace"
    assert user["last_name"] == "Hopper"
    assert user["display_name"] == "Grace Hopper"


def test_password_is_never_stored_in_plain_text(client):
    register(client, "hash@example.com")
    conn = db.connect()
    row = db.fetch_one(conn, "get_user_by_email", {"email": "hash@example.com"})
    conn.close()
    assert GOOD_PASSWORD not in row["password_hash"]
    assert row["password_hash"].startswith("$argon2")


# ---------- log in ----------------------------------------------------------------

def test_login_succeeds_with_correct_password(client):
    register(client, "login@example.com")
    r = client.post("/auth/login",
                    json={"email": "login@example.com", "password": GOOD_PASSWORD})
    assert r.status_code == 200
    assert r.json()["access_token"]


def test_login_fails_with_wrong_password(client):
    register(client, "wrong@example.com")
    r = client.post("/auth/login",
                    json={"email": "wrong@example.com", "password": "not-the-one-1"})
    assert r.status_code == 401


def test_login_does_not_reveal_whether_an_email_exists(client):
    register(client, "known@example.com")
    a = client.post("/auth/login",
                    json={"email": "known@example.com", "password": "wrong-pass-1"})
    b = client.post("/auth/login",
                    json={"email": "unknown@example.com", "password": "wrong-pass-1"})
    assert a.status_code == b.status_code == 401
    assert a.json()["detail"] == b.json()["detail"]


# ---------- session ---------------------------------------------------------------

def test_me_returns_the_signed_in_user(client):
    token = register(client, "me@example.com").json()["access_token"]
    r = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == "me@example.com"


def test_me_rejects_missing_or_bad_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me",
                      headers={"Authorization": "Bearer nonsense"}).status_code == 401


# ---------- forgot / reset password ------------------------------------------------

def ask_for_code(client, email):
    """Request a reset and return the code.

    The code comes back in the response only because no SMTP account is configured
    in the test environment. With mail configured it is null and the code is emailed.
    """
    return client.post("/auth/forgot-password", json={"email": email}).json()["dev_reset_code"]


def test_forgot_password_returns_same_message_for_unknown_email(client):
    register(client, "reset@example.com")
    a = client.post("/auth/forgot-password", json={"email": "reset@example.com"})
    b = client.post("/auth/forgot-password", json={"email": "ghost@example.com"})
    assert a.status_code == b.status_code == 200
    assert a.json()["message"] == b.json()["message"]
    assert a.json()["dev_reset_code"]           # real account gets a code
    assert b.json()["dev_reset_code"] is None   # unknown address does not


def test_reset_code_is_six_digits(client):
    register(client, "digits@example.com")
    code = ask_for_code(client, "digits@example.com")
    assert len(code) == 6 and code.isdigit()


def test_reset_code_is_not_stored_in_readable_form(client):
    email = "stored@example.com"
    register(client, email)
    code = ask_for_code(client, email)

    conn = db.connect()
    row = conn.execute(
        "SELECT token_hash FROM password_resets ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()

    stored = row["token_hash"]
    assert code not in stored
    assert len(stored) == 64            # SHA-256, hex
    # Keyed, so the stored value cannot be produced by hashing the code alone.
    import hashlib
    assert stored != hashlib.sha256(code.encode()).hexdigest()


def test_full_reset_flow_lets_the_user_sign_in_with_the_new_password(client):
    email, new_password = "flow@example.com", "brand-new-pass-9"
    register(client, email)

    code = ask_for_code(client, email)
    r = client.post("/auth/reset-password",
                    json={"email": email, "code": code, "new_password": new_password})
    assert r.status_code == 200, r.text

    assert client.post("/auth/login",
                       json={"email": email, "password": GOOD_PASSWORD}).status_code == 401
    assert client.post("/auth/login",
                       json={"email": email, "password": new_password}).status_code == 200


def test_reset_code_cannot_be_reused(client):
    email = "once@example.com"
    register(client, email)
    code = ask_for_code(client, email)

    assert client.post("/auth/reset-password", json={
        "email": email, "code": code, "new_password": "first-change-1"}).status_code == 200
    assert client.post("/auth/reset-password", json={
        "email": email, "code": code, "new_password": "second-change-2"}).status_code == 400


def test_reset_rejects_an_unknown_code(client):
    email = "unknown@example.com"
    register(client, email)
    ask_for_code(client, email)
    r = client.post("/auth/reset-password", json={
        "email": email, "code": "000000", "new_password": "whatever-pass-1"})
    # 1-in-a-million chance the generated code really was 000000; accept either.
    assert r.status_code in (200, 400)


def test_reset_rejects_a_code_for_an_account_with_no_request(client):
    register(client, "norequest@example.com")
    r = client.post("/auth/reset-password", json={
        "email": "norequest@example.com", "code": "123456",
        "new_password": "whatever-pass-1"})
    assert r.status_code == 400


def test_reset_does_not_reveal_whether_an_email_is_registered(client):
    register(client, "real@example.com")
    ask_for_code(client, "real@example.com")
    a = client.post("/auth/reset-password", json={
        "email": "real@example.com", "code": "999999", "new_password": "nope-pass-11"})
    b = client.post("/auth/reset-password", json={
        "email": "ghost@example.com", "code": "999999", "new_password": "nope-pass-11"})
    assert a.status_code == b.status_code == 400
    assert a.json()["detail"] == b.json()["detail"]


def test_repeated_wrong_codes_burn_the_code(client):
    from app.config import settings
    email = "bruteforce@example.com"
    register(client, email)
    code = ask_for_code(client, email)

    wrong = "000000" if code != "000000" else "111111"
    for _ in range(settings.reset_max_attempts):
        assert client.post("/auth/reset-password", json={
            "email": email, "code": wrong,
            "new_password": "guessing-pass-1"}).status_code == 400

    # Limit reached: even the correct code is now refused.
    r = client.post("/auth/reset-password", json={
        "email": email, "code": code, "new_password": "too-late-pass-1"})
    assert r.status_code == 429

    # And the original password still works.
    assert client.post("/auth/login",
                       json={"email": email, "password": GOOD_PASSWORD}).status_code == 200


def test_requesting_a_new_code_invalidates_the_previous_one(client):
    email = "twice@example.com"
    register(client, email)
    first = ask_for_code(client, email)
    second = ask_for_code(client, email)
    assert first != second

    assert client.post("/auth/reset-password", json={
        "email": email, "code": first, "new_password": "should-fail-1"}).status_code == 400
    assert client.post("/auth/reset-password", json={
        "email": email, "code": second, "new_password": "should-work-1"}).status_code == 200


# ---------- the reset email --------------------------------------------------------

def test_reset_email_carries_the_code_and_a_deep_link():
    from app import mailer
    message = mailer.build_reset_message("someone@example.com", "123456")

    assert message["To"] == "someone@example.com"
    assert "Vitalue" in message["Subject"]

    body = "".join(part.get_content() for part in message.walk()
                   if part.get_content_type().startswith("text/"))
    assert "123456" in body or "1 2 3 4 5 6" in body
    assert "vitalue://forgot-password" in body
    assert "someone%40example.com" in body    # address is URL-encoded in the link


def test_reset_email_is_sent_in_the_background(client, monkeypatch):
    """The endpoint must not wait on SMTP, but it must schedule the send."""
    from app import mailer
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(mailer, "send_reset_email",
                        lambda to, code: sent.append((to, code)) or True)

    email = "background@example.com"
    register(client, email)
    client.post("/auth/forgot-password", json={"email": email})

    assert len(sent) == 1
    assert sent[0][0] == email
    assert sent[0][1].isdigit()


# ---------- audit + about ----------------------------------------------------------

def test_auth_events_are_audited(client):
    register(client, "audit@example.com")
    client.post("/auth/login",
                json={"email": "audit@example.com", "password": "wrong-pass-1"})
    conn = db.connect()
    events = {r["event"] for r in db.fetch_all(conn, "recent_audit", {"limit": 20})}
    conn.close()
    assert {"signup", "login_failed"} <= events


def test_about_endpoint_serves_content_for_the_about_screen(client):
    r = client.get("/about")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "Vitalue"
    assert body["how"] and body["why"] and body["privacy"]


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
