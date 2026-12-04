
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from urllib.parse import quote

from .config import settings

SUBJECT = "Your Vitalue password reset code"


def reset_link(email: str, code: str) -> str:
    
    return f"{settings.app_link_base}?email={quote(email)}&code={quote(code)}"


def _plain_text(code: str, link: str, minutes: str) -> str:
    return f"""Vitalue — password reset

Your reset code is:

    {code}

Enter it in the Vitalue app to choose a new password. The code expires in
{minutes} and can be used once.

If your device opens Vitalue automatically, you can use this link instead:
{link}

If you did not ask to reset your password, you can ignore this email — nothing
has changed on your account.

--
Vitalue — vital care, clear value.
This is an automated message; replies are not monitored.
"""


def _html(code: str, link: str, minutes: str) -> str:
    # Deliberately plain: inline styles, tables avoided, no external images. Email
    # clients strip stylesheets and block remote content by default.
    spaced = " ".join(code)
    return f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#F6F8FB;
               font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
               color:#0F172A;">
    <div style="max-width:480px;margin:0 auto;background:#FFFFFF;border-radius:16px;
                border:1px solid #E2E8F0;padding:32px;">

      <p style="margin:0 0 4px;font-size:26px;font-weight:800;letter-spacing:-0.5px;">
        <span style="color:#6366F1;">vital</span><span style="color:#14B8A6;">ue</span>
      </p>
      <p style="margin:0 0 28px;font-size:11px;letter-spacing:2px;color:#64748B;">
        VITAL CARE, CLEAR VALUE
      </p>

      <h1 style="margin:0 0 12px;font-size:20px;">Reset your password</h1>
      <p style="margin:0 0 24px;font-size:15px;line-height:22px;color:#334155;">
        Enter this code in the Vitalue app to choose a new password.
      </p>

      <div style="background:#F6F8FB;border:1px solid #E2E8F0;border-radius:12px;
                  padding:20px;text-align:center;margin-bottom:24px;">
        <div style="font-size:34px;font-weight:700;letter-spacing:10px;
                    color:#0F172A;font-family:Menlo,Consolas,monospace;">{spaced}</div>
      </div>

      <p style="margin:0 0 24px;font-size:14px;line-height:21px;color:#64748B;">
        The code expires in {minutes} and can be used once.
      </p>

      <p style="margin:0 0 28px;">
        <a href="{link}"
           style="display:inline-block;background:#6366F1;color:#FFFFFF;
                  text-decoration:none;font-weight:700;font-size:15px;
                  padding:14px 24px;border-radius:12px;">Open Vitalue</a>
      </p>

      <p style="margin:0;font-size:13px;line-height:20px;color:#64748B;
                border-top:1px solid #E2E8F0;padding-top:20px;">
        If you did not ask to reset your password you can ignore this email —
        nothing has changed on your account.
      </p>
    </div>
  </body>
</html>"""


def _minutes_phrase() -> str:
    """Turn the SQLite modifier '+15 minutes' into '15 minutes' for the message."""
    return settings.reset_token_ttl.lstrip("+").strip() or "a short while"


def build_reset_message(to_email: str, code: str) -> EmailMessage:
    link = reset_link(to_email, code)
    minutes = _minutes_phrase()

    message = EmailMessage()
    message["Subject"] = SUBJECT
    message["From"] = formataddr((settings.mail_from_name, settings.mail_sender))
    message["To"] = to_email
    message["Auto-Submitted"] = "auto-generated"

    message.set_content(_plain_text(code, link, minutes))
    message.add_alternative(_html(code, link, minutes), subtype="html")
    return message


def _deliver(message: EmailMessage) -> None:
    
    context = ssl.create_default_context()

    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, 465,
                              context=context, timeout=20) as server:
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()                      # required again after the TLS upgrade
        server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(message)


def send_reset_email(to_email: str, code: str) -> bool:
    
    message = build_reset_message(to_email, code)

    if not settings.mail_configured:
        print(
            "\n[vitalue] EMAIL NOT CONFIGURED — message not sent.\n"
            f"          To    : {to_email}\n"
            f"          Code  : {code}\n"
            f"          Link  : {reset_link(to_email, code)}\n"
            "          Set VITALUE_SMTP_USER and VITALUE_SMTP_PASSWORD to send it.\n"
        )
        return False

    try:
        _deliver(message)
        print(f"[vitalue] reset email sent to {to_email}")
        return True
    except Exception as exc:                       # noqa: BLE001 — see docstring
        # The code itself is never logged on this path: a failed send should not
        # leave a working credential sitting in the server log.
        print(f"[vitalue] FAILED to send reset email to {to_email}: "
              f"{type(exc).__name__}: {exc}")
        return False
