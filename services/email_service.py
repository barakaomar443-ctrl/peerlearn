"""Outgoing email over SMTP (used for password resets).

Configure in `.env` (server side only; credentials are never shown in the browser):

    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587                 # 587 = STARTTLS (default), 465 = SSL
    SMTP_USER=you@gmail.com
    SMTP_PASSWORD=app-password    # Gmail: an "App password", not your normal password
    SMTP_FROM=PeerLearn <you@gmail.com>     # optional, defaults to SMTP_USER
    SMTP_SECURITY=starttls        # starttls (default) | ssl | none (local test servers only)

The older PEERLEARN_SMTP_* names (HOST, PORT, USERNAME, PASSWORD, FROM, SSL, STARTTLS) are accepted too, so one
set of settings serves password-reset mail and notification mail, locally (.env) and on Streamlit Cloud (Secrets).
"""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

log = logging.getLogger("peerlearn.email")
last_error: str = ""          # code of the most recent failed send (shown to admins only)


_ALIASES = {
    "SMTP_HOST": ("PEERLEARN_SMTP_HOST",),
    "SMTP_PORT": ("PEERLEARN_SMTP_PORT",),
    "SMTP_USER": ("SMTP_USERNAME", "PEERLEARN_SMTP_USERNAME"),
    "SMTP_PASSWORD": ("PEERLEARN_SMTP_PASSWORD",),
    "SMTP_FROM": ("PEERLEARN_SMTP_FROM",),
}
_TRUE = ("1", "true", "yes", "on")


def _env(name: str, default: str = "") -> str:
    from services import ai_service
    ai_service._load_env_file()           # shared .env loader: edits apply without a restart
    for key in (name, *_ALIASES.get(name, ())):
        value = (os.environ.get(key) or "").strip()
        if value:
            return value
    return default


def _security() -> str:
    explicit = _env("SMTP_SECURITY").lower()
    if explicit:
        return explicit
    if (os.environ.get("PEERLEARN_SMTP_SSL") or "").strip().lower() in _TRUE:
        return "ssl"
    if (os.environ.get("PEERLEARN_SMTP_STARTTLS") or "true").strip().lower() not in _TRUE:
        return "none"
    return "starttls"


def get_email_status() -> dict:
    """Key-free description of the SMTP setup."""
    host, user = _env("SMTP_HOST"), _env("SMTP_USER")
    sender = _env("SMTP_FROM") or user
    try:
        port = int(_env("SMTP_PORT", "587") or 587)
    except ValueError:
        port = 587
    return {
        "configured": bool(host and sender),
        "host": host, "port": port,
        "security": _security(),
        "sender": sender, "has_login": bool(user and _env("SMTP_PASSWORD")),
    }


def send_email(to: str, subject: str, text: str, html: str | None = None) -> tuple[bool, str]:
    """Send one message. Returns (ok, error_code). Error codes: not_configured, auth, connection, rejected, error."""
    global last_error
    ok, code = _send(to, subject, text, html)
    last_error = "" if ok else code
    return ok, code


def _send(to, subject, text, html):
    status = get_email_status()
    if not status["configured"]:
        return False, "not_configured"
    name, address = parseaddr(status["sender"])
    msg = EmailMessage()
    try:
        msg["Subject"] = subject
        msg["From"] = formataddr((name or "PeerLearn", address or status["sender"]))
        msg["To"] = to
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
    except ValueError:                      # e.g. line breaks in a header value
        return False, "rejected"
    try:
        context = ssl.create_default_context()
        if status["security"] == "ssl":
            server = smtplib.SMTP_SSL(status["host"], status["port"], timeout=20, context=context)
        else:
            server = smtplib.SMTP(status["host"], status["port"], timeout=20)
        with server:
            if status["security"] == "starttls":
                server.starttls(context=context)
            if status["has_login"]:
                server.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
            server.send_message(msg)
        return True, ""
    except smtplib.SMTPAuthenticationError:
        log.warning("SMTP login was rejected")
        return False, "auth"
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError):
        log.warning("SMTP server refused the message")
        return False, "rejected"
    except (OSError, smtplib.SMTPException) as exc:     # DNS, refused connection, timeout, TLS
        log.warning("SMTP connection problem: %s", type(exc).__name__)
        return False, "connection"
