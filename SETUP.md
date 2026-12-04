# Vitalue — Setup Guide

Vitalue estimates out-of-pocket diagnostic imaging costs at Chicagoland
hospitals using published CMS price transparency data.

This folder contains the full source for the FastAPI backend and the
React Native (Expo) mobile app. Dependencies are **not** included — you
install them once with the steps below.

---

## 1. Prerequisites

Install these first:

| Requirement | Version | Check with |
|---|---|---|
| Python | 3.11 or newer | `python --version` |
| Node.js | 18 or newer | `node --version` |
| Expo Go (phone app) | latest | App Store / Play Store |

Your computer and your phone must be on the **same Wi-Fi network**.
The phone connects directly to the backend running on your computer, so
a guest network or a network with client isolation will not work.

---

## 2. Backend

From this folder, in PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Configuration

Copy the example environment file and open it:

```powershell
Copy-Item .env.example .env
notepad .env
```

`VITALUE_JWT_SECRET` is deliberately blank. The backend **refuses to
start** without it — that is intended behaviour, not a bug. Generate a
value:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste the output as the value of `VITALUE_JWT_SECRET` and save.

Every other variable can stay at its default. The email variables are
only needed if you want password-reset codes delivered by email; leave
them blank and the reset flow still works, it just logs the code to the
console instead of sending it.

### Database

A database is already included at `backend/data/vitalue.db`. It holds
the hospital, procedure, payer, plan and rate data the app needs, and
**no user accounts** — you create your own on first run.

Confirm the schema is current:

```powershell
.\.venv\Scripts\python.exe -c "from app.db import migrate; print(migrate())"
```

An empty list `[]` is the correct result. It means every migration has
already been applied.

---

## 3. Mobile app

```powershell
cd ..\mobile
npm install
```

This takes a few minutes the first time.

---

## 4. Run it

From the top-level folder:

```powershell
cd ..
.\start.ps1
```

This starts the backend and the Expo development server. A QR code
appears in the terminal — scan it with your phone camera (iOS) or from
inside the Expo Go app (Android).

To run the two halves separately instead:

```powershell
# terminal 1
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# terminal 2
cd mobile
npx expo start
```

The `--host 0.0.0.0` matters: without it the backend only listens on
localhost and your phone cannot reach it.

---

## 5. First run

The app opens on a splash screen, then the sign-in screen. There are no
accounts yet, so tap **Create Account**.

After creating an account you are returned to the sign-in screen —
this is intentional, not a bug. Sign in with the credentials you just
created.

Then: pick a procedure, confirm it, choose your insurance payer and
plan, and the compare screen lists estimated out-of-pocket costs across
hospitals. Each hospital has a **View on Map** link that opens Apple
Maps or Google Maps.

Note: sign-in allows **3 failed attempts**, then locks that email
address for 15 minutes. If you lock yourself out while testing, either
wait, or clear it:

```powershell
cd backend
.\.venv\Scripts\python.exe -c "import sqlite3; sqlite3.connect('data/vitalue.db').execute('delete from login_attempts').connection.commit()"
```

---

## 6. Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests\ -q
```

Expected: all tests pass, around 95% coverage.

---

## Troubleshooting

**Backend exits immediately on startup**
`VITALUE_JWT_SECRET` is missing or still blank in `backend/.env`.
See section 2.

**App shows a network error / cannot reach the server**
The phone and computer are on different networks, or the backend was
started without `--host 0.0.0.0`. Also check Windows Firewall is not
blocking Python on port 8000.

**`No module named pytest` / `No module named fastapi`**
You are running the system Python instead of the virtual environment.
Always use `.\.venv\Scripts\python.exe`, not `python`.

**Expo QR code scans but nothing loads**
Make sure Expo Go is installed and up to date, and that you are not on
a VPN on either device.

---

## What is not in this folder

Deliberately excluded:

- `backend/.venv/` and `mobile/node_modules/` — machine-specific, you
  install them above
- `backend/.env` — contains secrets and is never distributed; build your
  own from `.env.example`
- The original development database with real user accounts, password
  hashes, reset codes and audit log

The project stores **no protected health information** of any kind.
That is an architectural decision: the app reasons over published
hospital price files and the plan parameters you enter, and never
handles clinical data.

Do not commit a `.env` file or a populated database to any repository.
