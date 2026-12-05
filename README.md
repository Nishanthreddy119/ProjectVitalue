# Vitalue

**Vital care, clear value.**

A mobile app that estimates what you'll personally owe for a medical procedure at a
specific hospital, under your own insurance plan — before you get the care.

---

## Why

I spent two weeks on the data before writing a word of the proposal. What I found: 32
Chicagoland hospitals publish usable price files. 888,146 price records across just four
of them. Zero matching insurer names between health systems, until I wrote something to
reconcile them.

The data is public. It's just unusable.

So Vitalue tells you what an MRI or CT scan will actually cost *you*, at a specific
hospital, under your own plan, before you get it.

A few decisions made deliberately:

- **Mobile-first**, because you need this answer standing in a clinic, not at a desk
  later. The market leader in this space has no mobile app at all.
- **A range, not a single number.** Hospitals now publish 10th, 50th and 90th percentile
  prices, and a point estimate would be a false promise.
- **All arithmetic is deterministic code.** Money is computed with `Decimal` and
  `ROUND_HALF_UP`, never by a language model.
- **No protected health information anywhere in the system.** This is an architectural
  decision, not a safeguard bolted on. The app reasons over published price files and the
  plan parameters you enter, and never touches clinical data.

Proposal walkthrough: https://lnkd.in/gz7dzXdU
LinkedIn: https://lnkd.in/p/giPqpr9F
Sprint 1 Walkthrough: https://youtu.be/t0murJGmndA 
LinkedIn: https://lnkd.in/p/gct_Zcft

Feedback genuinely welcome.

---

## What it does

1. Search for a procedure — MRI, CT, X-ray and similar imaging studies
2. Confirm the procedure
3. Choose your insurance payer and plan
4. See estimated out-of-pocket cost across hospitals, side by side, with a map link to
   each one

Estimates combine the hospital's published negotiated rate for that procedure and payer
with your plan's deductible, coinsurance and out-of-pocket maximum.

---

## Running it

Full step-by-step instructions, including prerequisites and troubleshooting, are in
[SETUP.md](SETUP.md). The short version:

### Backend

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # Windows: .venv\Scripts\pip install -r requirements.txt

cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste into VITALUE_JWT_SECRET

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The database is created and migrated automatically on first start. It ships empty — see
`backend/tools/` for the extraction and loading scripts that populate it from hospital
price files.

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

`--host 0.0.0.0` matters: without it the backend only listens on localhost and a phone on
the same network cannot reach it.

### Mobile app

```bash
cd mobile
npm install
npx expo start
```

Press `a` for Android, `i` for iOS, or scan the QR code with Expo Go. On a physical
device the app discovers your computer's address at runtime from the Expo host, so no
manual IP configuration is needed — just keep the phone and the computer on the same
Wi-Fi network.

### Tests

```bash
cd backend
python -m pytest tests -q
```

149 tests, 95% coverage. `engine.py`, `payers.py`, `routes_estimate.py`, `schemas.py` and
`security.py` are at 100%; the SMTP send path in `mailer.py` is deliberately not
exercised.

---

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Service check |
| `GET` | `/about` | Content for the About Us screen |
| `POST` | `/auth/signup` | Create an account |
| `POST` | `/auth/login` | Sign in, returns a session token |
| `POST` | `/auth/forgot-password` | Request a reset code |
| `POST` | `/auth/reset-password` | Set a new password using the code |
| `GET` | `/auth/me` | The signed-in user (requires `Authorization: Bearer …`) |

The catalogue and estimate endpoints are listed, with full request and response schemas,
at `/docs` once the backend is running.

---

## Security decisions

- **Argon2id password hashing.** The plain password is never stored, logged, or returned.
  Verified by a test that reads the database directly.
- **Three failed sign-in attempts lock the address for 15 minutes.** The whole policy
  lives in one module, `app/lockout.py`, with an injectable clock so it can be tested
  without waiting. The check runs *before* the password is verified, and any email string
  is tracked whether or not it is registered — otherwise the lockout itself would reveal
  which accounts exist.
- **Login and forgot-password do not reveal whether an email is registered.** Both return
  the same response for known and unknown addresses. Reset emails are sent through
  `BackgroundTasks` so SMTP latency cannot leak account existence through response timing.
  Sign-up is the deliberate exception — the form has to tell you the address is taken.
- **Reset codes are single-use, expire in 30 minutes, and are stored keyed with
  HMAC-SHA256.** Requesting a new code invalidates the previous one. A database leak does
  not hand out working reset links.
- **Every authentication event is written to `audit_log`** — sign-ups, logins, failed
  logins, lockouts, reset requests and password changes.
- **No secrets in the repository.** All configuration comes from the environment. There
  is no fallback JWT secret: the backend refuses to start without `VITALUE_JWT_SECRET`,
  because a hardcoded default in a public repo would let anyone forge a session token for
  any account.
- **No protected health information.** Sign-up asks for a name and an email address only.

---

## Layout

```
backend/
  app/
    main.py             FastAPI app, /health and /about
    routes_auth.py      signup, login, forgot, reset, me
    routes_estimate.py  procedure search, rates, cost estimates
    engine.py           deterministic cost arithmetic (Decimal, ROUND_HALF_UP)
    catalogue.py        procedures and aliases
    payers.py           insurer name reconciliation across health systems
    lockout.py          sign-in attempt policy
    security.py         Argon2 hashing, reset codes, JWT
    mailer.py           reset-code delivery
    db.py               SQLite connection, migration runner, named-query loader
    config.py           environment configuration
    schemas.py          request/response validation
    sql/auth.sql        every SQL statement the app runs, addressed by name
  migrations/           001–007, ordered .sql files
  tests/                149 tests across six modules
  tools/
    extract_snapshot.py build a price snapshot from hospital transparency files
    load_snapshot.py    load a snapshot into the database
    diagnose_csv.py     inspect a raw hospital price file
tools/
  week1feasibilitygate.py   the feasibility study that decided the project was viable

mobile/
  app/
    index.tsx             splash
    login.tsx             sign in (the signed-out root)
    signup.tsx            create account
    forgot-password.tsx   request code + set new password
    about.tsx             About Us
    home.tsx              signed-in home
    search.tsx            find a procedure
    confirm.tsx           confirm the chosen procedure
    plan.tsx              choose payer and plan
    estimate.tsx          single-hospital estimate
    compare.tsx           estimates across hospitals
    _layout.tsx           navigation
  src/
    api.ts            typed API client and token storage
    catalogue.ts      procedure lookup
    plan-store.ts     selected payer and plan
    components.tsx    shared UI
    theme.ts          colours and spacing derived from the logo
```

Queries live in `.sql` files addressed by name rather than an ORM, and migrations are
ordered `.sql` files rather than a migration framework. Both choices are recorded in the
proposal (Section 5.1) along with the conditions that would reverse them.
