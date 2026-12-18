"""Outgoing email over SMTP (used for password resets).

Configure in `.env` (server side only; credentials are never shown in the browser):

    SMTP_HOST=smtp.gmail.com
    SMTP_PORT=587                 # 587 = STARTTLS (default), 465 = SSL
    SMTP_USER=you@gmail.com
    SMTP_PASSWORD=app-password    # Gmail: an "App password", not your normal password
    SMTP_FROM=PeerLearn <you@gmail.com>     # optional, defaults to SMTP_USER
    SMTP_SECURITY=starttls        # starttls (default) | ssl | none (local test servers only)
    SMTP_TIMEOUT=10               # seconds to wait for the mail server (3-60, default 10)

Gmail: smtp.gmail.com, port 587 + starttls (or 465 + ssl), the full Gmail address as SMTP_USER and a 16-character
App password (needs 2-Step Verification). Spaces inside the App password are ignored for Gmail. Port 465 is treated
as SSL automatically unless SMTP_SECURITY says otherwise.

The older PEERLEARN_SMTP_* names (HOST, PORT, USERNAME, PASSWORD, FROM, SSL, STARTTLS) are accepted too, so one
set of settings serves password-reset mail and notification mail, locally (.env) and on Streamlit Cloud (Secrets).
"""

import logging
import os
import smtplib
import socket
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


_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def _security() -> str:
    """'starttls' | 'ssl' | 'none'. Explicit SMTP_SECURITY wins; otherwise port 465 means SSL (a very common
    Gmail mistake is 465 + starttls, which just hangs until the timeout)."""
    explicit = _env("SMTP_SECURITY").lower()
    if explicit in ("ssl", "tls", "smtps"):
        return "ssl"
    if explicit in ("none", "plain", "off"):
        return "none"
    if explicit:                                   # "starttls" or an unknown word: the safe default
        return "starttls"
    if (os.environ.get("PEERLEARN_SMTP_SSL") or "").strip().lower() in _TRUE:
        return "ssl"
    if (os.environ.get("PEERLEARN_SMTP_STARTTLS") or "true").strip().lower() not in _TRUE:
        return "none"
    return "ssl" if _port() == 465 else "starttls"


def _port() -> int:
    try:
        return int(_env("SMTP_PORT", "587") or 587)
    except ValueError:
        return 587


def _timeout() -> float:
    try:
        return min(60.0, max(3.0, float(_env("SMTP_TIMEOUT", "10") or 10)))
    except ValueError:
        return 10.0


def _is_gmail(host: str) -> bool:
    host = (host or "").lower()
    return host.endswith("gmail.com") or host.endswith("googlemail.com")


def _login_password(host: str) -> str:
    """Google shows App passwords as 'abcd efgh ijkl mnop'. Pasting them with the spaces is normal, so drop them."""
    password = _env("SMTP_PASSWORD")
    return "".join(password.split()) if _is_gmail(host) else password


def get_email_status() -> dict:
    """Key-free description of the SMTP setup (never contains the password)."""
    host, user = _env("SMTP_HOST"), _env("SMTP_USER")
    sender = _env("SMTP_FROM") or user
    return {
        "configured": bool(host and sender),
        "host": host, "port": _port(),
        "security": _security(),
        "sender": sender, "has_login": bool(user and _env("SMTP_PASSWORD")),
        "timeout": _timeout(),
    }


def send_email(to: str, subject: str, text: str, html: str | None = None) -> tuple[bool, str]:
    """Send one message. Returns (ok, error_code).

    Error codes: not_configured, auth (bad user/App password), tls (secure channel could not be set up, or the
    setup would send the password unencrypted), timeout, connection (DNS, refused, dropped), rejected (the server
    or the address refused the message), error (anything unexpected). Never raises, never logs credentials.
    """
    global last_error
    try:
        ok, code = _send(to, subject, text, html)
    except Exception as exc:                  # last resort: a mail problem must never crash the page that called us
        log.warning("Unexpected email error: %s", type(exc).__name__)
        ok, code = False, "error"
    last_error = "" if ok else code
    return ok, code


def _send(to, subject, text, html):
    status = get_email_status()
    if not status["configured"]:
        return False, "not_configured"
    host, port, security = status["host"], status["port"], status["security"]
    if security == "none" and status["has_login"] and host.lower() not in _LOCAL_HOSTS:
        log.warning("Refusing to send an SMTP password without encryption (SMTP_SECURITY=none on a remote host)")
        return False, "tls"
    name, address = parseaddr(status["sender"])
    msg = EmailMessage()
    try:
        msg["Subject"] = subject
        msg["From"] = formataddr((name or "PeerLearn", address or status["sender"]))
        msg["To"] = to
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
    except (ValueError, UnicodeError):        # e.g. line breaks in a header value
        return False, "rejected"
    timeout = status["timeout"]
    try:
        context = ssl.create_default_context()
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
        else:
            server = smtplib.SMTP(host, port, timeout=timeout)
        # smtplib introduces itself with the OS host name, which can fail to encode (UnicodeEncodeError) when the
        # machine name is not plain ASCII. The name is only used at the EHLO step, so a fixed one is set before it.
        server.local_hostname = "localhost"
        with server:
            if security == "starttls":
                server.starttls(context=context)
            if status["has_login"]:
                server.login(_env("SMTP_USER"), _login_password(host))
            server.send_message(msg)
        return True, ""
    except smtplib.SMTPAuthenticationError:
        log.warning("SMTP login was rejected")
        return False, "auth"
    except smtplib.SMTPSenderRefused as exc:
        # Gmail answers 530 "Authentication Required" when no login was sent: that is a credentials problem.
        if exc.smtp_code in (530, 534, 535):
            log.warning("SMTP server requires (valid) authentication")
            return False, "auth"
        log.warning("SMTP server refused the sender")
        return False, "rejected"
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError):
        log.warning("SMTP server refused the message")
        return False, "rejected"
    except smtplib.SMTPNotSupportedError:      # server has no STARTTLS / AUTH
        log.warning("SMTP server does not support the requested security mode")
        return False, "tls"
    except (ssl.SSLError, ssl.CertificateError) as exc:
        log.warning("SMTP TLS problem: %s", type(exc).__name__)
        return False, "tls"
    except (TimeoutError, socket.timeout):
        log.warning("SMTP server did not answer within %.0f seconds", timeout)
        return False, "timeout"
    except smtplib.SMTPServerDisconnected as exc:
        # smtplib reports a silent server as "Connection unexpectedly closed: timed out"
        if "timed out" in str(exc).lower():
            log.warning("SMTP server did not answer within %.0f seconds", timeout)
            return False, "timeout"
        log.warning("SMTP server closed the connection")
        return False, "connection"
    except (OSError, smtplib.SMTPException) as exc:     # DNS, refused connection, dropped connection
        log.warning("SMTP connection problem: %s", type(exc).__name__)
        return False, "connection"
    except UnicodeError:                        # e.g. a non-ASCII recipient the server cannot accept
        return False, "rejected"
