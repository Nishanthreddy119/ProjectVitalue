"""Diagnose email sending, without going through the app.

Tries both Gmail ports and reports exactly which step fails — reachability, TLS,
login, or sending. Far quicker than restarting the server and triggering a reset each
time you change something.

Run from the backend folder, with the virtual environment active:

    python check_email.py            # test the connection and sign-in only
    python check_email.py --send     # also send yourself a real test message
"""
from __future__ import annotations

import smtplib
import socket
import ssl
import sys
from email.message import EmailMessage

from app.config import settings

PORTS = (587, 465)
TIMEOUT = 15


def mask(value: str) -> str:
    if not value:
        return "(not set)"
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:2]}{'*' * (len(value) - 4)}{value[-2:]}"


def heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


def check_settings() -> bool:
    heading("SETTINGS")
    print(f"  host            : {settings.smtp_host}")
    print(f"  port            : {settings.smtp_port}")
    print(f"  user            : {settings.smtp_user or '(not set)'}")
    print(f"  password        : {mask(settings.smtp_password)} "
          f"({len(settings.smtp_password)} characters)")
    print(f"  from            : {settings.mail_sender or '(not set)'}")

    ok = True
    if not settings.smtp_user or not settings.smtp_password:
        print("\n  Email is not configured. Set VITALUE_SMTP_USER and "
              "VITALUE_SMTP_PASSWORD in backend/.env")
        return False

    if len(settings.smtp_password) != 16:
        print(f"\n  WARNING: a Gmail App Password is exactly 16 characters; this one "
              f"is {len(settings.smtp_password)}.")
        print("           Remove any spaces, and make sure it is an App Password "
              "rather than your normal Google password.")
        ok = False

    if " " in settings.smtp_password:
        print("\n  WARNING: the password contains a space. Google displays it in four "
              "groups,\n           but it must be entered as one unbroken string.")
        ok = False

    return ok


def reachable(port: int) -> bool:
    try:
        with socket.create_connection((settings.smtp_host, port), timeout=TIMEOUT):
            return True
    except OSError as exc:
        print(f"    cannot open a connection: {exc}")
        return False


def try_port(port: int) -> bool:
    print(f"\n  port {port}")
    if not reachable(port):
        print("    [FAIL] blocked before SMTP even starts — firewall or network")
        return False
    print("    [ ok ] reachable")

    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, 465,
                                  context=context, timeout=TIMEOUT) as server:
                print("    [ ok ] TLS established")
                server.login(settings.smtp_user, settings.smtp_password)
                print("    [ ok ] signed in")
        else:
            with smtplib.SMTP(settings.smtp_host, port, timeout=TIMEOUT) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                print("    [ ok ] TLS established")
                server.login(settings.smtp_user, settings.smtp_password)
                print("    [ ok ] signed in")
        return True

    except smtplib.SMTPAuthenticationError as exc:
        print(f"    [FAIL] rejected sign-in: {exc.smtp_code} "
              f"{exc.smtp_error.decode(errors='replace') if isinstance(exc.smtp_error, bytes) else exc.smtp_error}")
        print("           The username or App Password is wrong. 2-Step Verification "
              "must be on,\n           and the password must be an App Password.")
    except smtplib.SMTPServerDisconnected as exc:
        print(f"    [FAIL] server closed the connection: {exc}")
        print("           Usually the network interfering with this port, not your "
              "credentials.")
    except ssl.SSLError as exc:
        print(f"    [FAIL] TLS problem: {exc}")
    except Exception as exc:                                       # noqa: BLE001
        print(f"    [FAIL] {type(exc).__name__}: {exc}")
    return False


def send_test(port: int) -> None:
    message = EmailMessage()
    message["Subject"] = "Vitalue — test message"
    message["From"] = settings.mail_sender
    message["To"] = settings.mail_sender
    message.set_content(
        "If you are reading this, Vitalue can send email.\n\n"
        f"Delivered over port {port}.\n"
    )

    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, 465,
                              context=context, timeout=TIMEOUT) as server:
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, port, timeout=TIMEOUT) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)

    print(f"\n  Test message sent to {settings.mail_sender} over port {port}.")
    print("  Check that inbox — and the spam folder.")


def main() -> int:
    print("\nVitalue — email check")

    if not check_settings():
        print()
        return 1

    heading("CONNECTION")
    working = [p for p in PORTS if try_port(p)]

    heading("RESULT")
    if not working:
        print("  Neither port works.")
        print("  If both failed as 'blocked', your network is filtering outbound SMTP —")
        print("  a phone hotspot is the quickest way to confirm that.")
        print("  If sign-in was rejected, regenerate the App Password at")
        print("  myaccount.google.com/apppasswords\n")
        return 1

    print(f"  Working port(s): {', '.join(str(p) for p in working)}")

    if settings.smtp_port not in working:
        print(f"\n  Your .env uses port {settings.smtp_port}, which did NOT work.")
        print(f"  Change it to:  VITALUE_SMTP_PORT={working[0]}")
    else:
        print(f"  Your .env already uses port {settings.smtp_port}. Good.")

    if "--send" in sys.argv:
        send_test(working[0])
    else:
        print("\n  Run with --send to deliver a real test message to yourself.")

    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
