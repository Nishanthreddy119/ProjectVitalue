"""Vitalue API — Sprint 1 (accounts) and Sprint 2 (catalogue and estimates)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .config import settings
from .routes_auth import router as auth_router
from .routes_estimate import router as estimate_router


def _report_configuration() -> None:
    """Print what the server actually loaded, at startup.

    Added after a configuration bug went unnoticed for weeks: settings were read from
    the environment, but nothing loaded backend/.env into it, so every value silently
    fell back to its default. Nothing failed — it just quietly did the wrong thing.
    Printing the resolved configuration makes that class of mistake visible in the
    first three seconds instead of during a demo.

    Secrets are never printed, only whether they are set.
    """
    jwt_state = ("DEVELOPMENT DEFAULT — set VITALUE_JWT_SECRET in backend/.env"
                 if settings.jwt_secret.startswith("dev-only-")
                 else "set from the environment")

    mail_state = (f"sending as {settings.mail_sender}"
                  if settings.mail_configured
                  else "NOT configured — reset codes will print here instead")

    print(
        "\n[vitalue] configuration"
        f"\n          environment : {settings.environment}"
        f"\n          database    : {settings.database_path}"
        f"\n          jwt secret  : {jwt_state}"
        f"\n          email       : {mail_state}"
        f"\n          reset code  : expires {settings.reset_token_ttl.lstrip('+')}, "
        f"{settings.reset_max_attempts} attempts\n"
    )


def _report_catalogue() -> None:
    """Say at startup whether there is any price data to serve.

    Without the snapshot loaded, every screen in the app reports "no published price
    yet" and the confirm screen declines to continue. That is correct behaviour, but
    it looks identical to a bug, so the server says plainly which it is.
    """
    try:
        conn = db.connect() if hasattr(db, "connect") else db.get_connection()
    except Exception:                                      # pragma: no cover
        return

    try:
        rates = conn.execute("SELECT COUNT(*) FROM rates").fetchone()[0]
        hospitals = conn.execute("SELECT COUNT(*) FROM hospitals").fetchone()[0]
    except Exception:
        print("[vitalue] catalogue  : tables missing — migrations have not run\n")
        return
    finally:
        conn.close()

    if rates == 0:
        print("[vitalue] catalogue  : EMPTY — run tools/extract_snapshot.py then "
              "tools/load_snapshot.py\n")
    else:
        print(f"[vitalue] catalogue  : {rates} rates across {hospitals} hospitals\n")


@asynccontextmanager
async def lifespan(_: FastAPI):
    applied = db.migrate()
    if applied:
        print(f"[vitalue] applied migrations: {', '.join(applied)}")
    _report_configuration()
    _report_catalogue()
    yield


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    version="0.2.0",
    description=(
        "Vitalue — vital care, clear value. "
        "Accounts and sessions; diagnostic imaging prices and cost-share estimates."
    ),
)

# The mobile client runs on a different origin during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if not settings.is_production else [],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "environment": settings.environment}


@app.get("/about", tags=["meta"])
def about() -> dict:
    """Content for the About Us screen, served from the API so it can be updated
    without shipping a new build of the app."""
    return {
        "name": "Vitalue",
        "tagline": "Vital care, clear value.",
        "summary": (
            "Vitalue is an AI powered application that tells you what a medical "
            "procedure will actually cost you at a specific hospital of your choice, "
            "under your own insurance plan before you receive the care."
        ),
        "why": [
            "Hospitals in the U.S. are required by law to publish their medical "
            "procedure prices, but the files hold hundreds of thousands of billing "
            "codes and are unusable by patients.",
            "The published price is not your price: your deductible and coinsurance "
            "can change it.",
            "Every hospital names the insurers differently, so prices cannot be "
            "compared without reconciling them first.",
        ],
        "how": [
            'Search in plain English — "MRI on my knee".',
            "Confirm the procedure yourself before any price is shown.",
            "Vitalue applies your insurance plan's deductible, co pay and "
            "out-of-pocket maximum.",
            "You get an honest estimated range, so you have a better understanding "
            "of the costs of your care.",
            "Compare the same prices across hospitals in the Chicagoland area.",
        ],
        "privacy": (
            "Vitalue does not store any medical records or personal information. "
            "Your account holds only your name and email address. All pricing data "
            "is public."
        ),
        "data_source": "CMS Hospital Price Transparency machine-readable files",
        "coverage": "Diagnostic imaging at participating Chicagoland hospitals",
    }


# Both routers. Sprint 1's authentication endpoints live under /auth; Sprint 2's
# catalogue and estimate endpoints sit at the root. Dropping either line removes
# those endpoints from the running server with no error at startup.
app.include_router(auth_router)
app.include_router(estimate_router)
