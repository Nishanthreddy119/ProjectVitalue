"""Configuration. Every secret comes from the environment — never from the repo."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env into the process environment BEFORE Settings is defined — the
# field defaults below are evaluated at class-definition time, so anything loaded
# afterwards would arrive too late to be seen.
#
# An absolute path, not a relative one, so the values load the same whether the server
# is started from backend/, from the project root, or by a test runner.
#
# override=False: a variable already set in the shell wins over the file. That is what
# lets the test suite point at a throwaway database without editing anyone's .env.
BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env", override=False)


@dataclass(frozen=True)
class Settings:
    app_name: str = "Vitalue API"
    environment: str = os.getenv("VITALUE_ENV", "development")

    database_path: str = os.getenv("VITALUE_DB", "data/vitalue.db")

    # Auth
    jwt_secret: str = os.getenv("VITALUE_JWT_SECRET", "dev-only-secret-not-for-production-use-32b")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = int(os.getenv("VITALUE_TOKEN_MINUTES", "120"))

    # Password reset.
    # Shorter than the old 30 minutes because the code is now six digits rather than a
    # 43-character token: less entropy, so a smaller window and a hard attempt limit.
    reset_token_ttl: str = os.getenv("VITALUE_RESET_TTL", "+15 minutes")
    reset_max_attempts: int = int(os.getenv("VITALUE_RESET_MAX_ATTEMPTS", "5"))

    # Password policy
    min_password_length: int = 10

    # Outbound email (SMTP). Empty user/password means "not configured" — the message
    # is printed to the server log instead of sent, so development needs no account.
    smtp_host: str = os.getenv("VITALUE_SMTP_HOST", "smtp.gmail.com")
    smtp_port: int = int(os.getenv("VITALUE_SMTP_PORT", "587"))
    smtp_user: str = os.getenv("VITALUE_SMTP_USER", "")
    smtp_password: str = os.getenv("VITALUE_SMTP_PASSWORD", "")
    mail_from: str = os.getenv("VITALUE_MAIL_FROM", "")
    mail_from_name: str = os.getenv("VITALUE_MAIL_FROM_NAME", "Vitalue")

    # Deep link in the reset email. Opens the app straight at the reset screen with
    # the address and code filled in. Requires an installed build — see mailer.py.
    app_link_base: str = os.getenv("VITALUE_APP_LINK", "vitalue://forgot-password")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def mail_configured(self) -> bool:
        return bool(self.smtp_user and self.smtp_password)

    @property
    def mail_sender(self) -> str:
        return self.mail_from or self.smtp_user


settings = Settings()

if settings.is_production and settings.jwt_secret.startswith("dev-only-"):
    raise RuntimeError(
        "VITALUE_JWT_SECRET must be set in production. Refusing to start with the "
        "development default."
    )

if settings.is_production and not settings.mail_configured:
    raise RuntimeError(
        "SMTP credentials must be set in production — otherwise password-reset codes "
        "would be written to the log instead of emailed. Refusing to start."
    )
