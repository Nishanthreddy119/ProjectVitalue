# Vitalue

**Vital care, clear value.**

A mobile app that estimates what a patient will owe for medical procedure at a specific
hospital, under their own insurance plan.

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste into VITALUE_JWT_SECRET

uvicorn app.main:app --reload --port 8000
```

The database is created and migrated automatically on first start.

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

### Tests

```bash
cd backend
python -m pytest tests -v
```

### Mobile app

```bash
cd mobile
npm install
npx expo start
```

Then press `a` for Android, `i` for iOS, or scan the QR code with Expo Go.

> **On a physical device**, `localhost` points at the phone, not your computer. Edit
> `mobile/app.json` → `expo.extra.apiUrl` and replace `localhost` with your computer's
> LAN address, e.g. `http://192.168.1.42:8000`.

---

## Screen flow

```
Welcome (1.8s)
      │
      ├── session found ──────────────▶ Home
      │
      └── no session ──▶ About Us ──┬──▶ Create account ──▶ Home
                                    ├──▶ Sign in ──────────▶ Home
                                    │        └──▶ Forgot password ──▶ Sign in
                                    └──▶ Skip for now ─────▶ Home (guest)
```

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Service check |
| `GET` | `/about` | Content for the About Us screen |
| `POST` | `/auth/signup` | Create an account, returns a session token |
| `POST` | `/auth/login` | Sign in, returns a session token |
| `POST` | `/auth/forgot-password` | Request a reset code |
| `POST` | `/auth/reset-password` | Set a new password using the code |
| `GET` | `/auth/me` | The signed-in user (requires `Authorization: Bearer …`) |

---

## Security decisions in this sprint

- **Argon2id password hashing.** The plain password is never stored, logged, or
  returned. Verified by a test that reads the database directly.
- **Login and forgot-password do not reveal whether an email is registered.** Both
  return the same response for known and unknown addresses, so the endpoints cannot be
  used to enumerate accounts. Sign-up is the deliberate exception — the form has to tell
  you the address is taken.
- **Reset tokens are single-use, expire in 30 minutes, and are stored hashed.** Asking
  for a new code invalidates the previous one. A database leak does not hand out working
  reset links.
- **Every authentication event is written to `audit_log`** — sign-ups, logins, failed
  logins, reset requests and password changes.
- **No secrets in the repository.** Configuration comes from the environment, and the
  app refuses to start in production with the development JWT secret.
- **No protected health information.** Sign-up asks only for an email address and an
  optional display name.

---

## Layout

```
backend/
  app/
    main.py           FastAPI app, /health and /about
    routes_auth.py    signup, login, forgot, reset, me
    security.py       Argon2 hashing, reset tokens, JWT
    db.py             SQLite connection, migration runner, named-query loader
    config.py         environment configuration
    schemas.py        request/response validation
    sql/auth.sql      every SQL statement the app runs, by name
  migrations/
    001_init.sql      users, password_resets, audit_log
  tests/
    test_auth.py      19 tests

mobile/
  app/
    index.tsx             welcome / splash
    about.tsx             About Us
    login.tsx             sign in
    signup.tsx            create account
    forgot-password.tsx   request code + set new password
    home.tsx              post-login placeholder
    _layout.tsx           navigation
  src/
    api.ts            typed API client and token storage
    components.tsx    shared UI
    theme.ts          colours and spacing from the logo
```

Queries live in `.sql` files rather than an ORM, and migrations are ordered `.sql`
files rather than a migration framework. Both choices are recorded in the proposal
(Section 5.1) along with the conditions that would reverse them.

---

## Note on the reset code

There is no mail service in Sprint 1. In development the API returns the reset code in
the response so the flow can be demonstrated end to end, and the app fills it in
automatically. In production that field is always `null` and the code is emailed.
Sending real email is Sprint 2 work.
