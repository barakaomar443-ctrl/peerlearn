"""
Authentication service: registration, login, and user lookup.

All permission checks for sensitive operations live here so pages
cannot bypass them by changing session state.
"""

import os

from database import get_connection, hash_password
from models import User
from utils.validators import (
    validate_email,
    validate_full_name,
    validate_password,
    validate_role,
    validate_username,
)


def _row_to_user(row) -> User:
    return User(
        id=row["id"],
        username=row["username"],
        email=row["email"],
        full_name=row["full_name"],
        role=row["role"],
        created_at=row["created_at"],
    )


def register_user(db_path, username, email, password, full_name, role):
    """Create a new account. Returns (user, error_message).

    Admin accounts can never be created through public registration.
    """
    for error in (
        validate_username(username),
        validate_email(email),
        validate_password(password),
        validate_full_name(full_name),
        validate_role(role, allow_admin=False),
    ):
        if error:
            return None, error

    conn = get_connection(db_path)
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (username.strip(), email.strip()),
        ).fetchone()
        if existing:
            return None, "That username or email is already registered."

        try:
            cursor = conn.execute(
                """INSERT INTO users (username, email, password_hash, full_name, role)
                   VALUES (?, ?, ?, ?, ?)""",
                (username.strip(), email.strip(), hash_password(password), full_name.strip(), role),
            )
            conn.commit()
        except Exception as exc:
            # Two submissions of the same form (double click, two tabs) can both pass the check above; the UNIQUE
            # constraint then rejects the second. Show the normal message instead of crashing the page.
            if _is_integrity_error(exc):
                return None, "That username or email is already registered."
            raise
        return get_user_by_id(db_path, cursor.lastrowid), None
    finally:
        conn.close()


def _is_integrity_error(exc: BaseException) -> bool:
    """True for sqlite3.IntegrityError and psycopg's IntegrityError/UniqueViolation (checked by name so that this
    module needs neither driver)."""
    return any(cls.__name__ in ("IntegrityError", "UniqueViolation") for cls in type(exc).__mro__)


LOGIN_FAILED = "Incorrect username/email or password. Please try again."
_DUMMY_HASH = None


def _dummy_hash() -> str:
    """A real bcrypt hash (computed once) used to spend the same time when the account does not exist."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("not-a-real-password-1")
    return _DUMMY_HASH


def login_user(db_path, username_or_email, password):
    """Verify credentials. Returns (user, error_message)."""
    if not username_or_email or not username_or_email.strip():
        return None, "Please enter your username or email."
    if not password:
        return None, "Please enter your password."

    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ? OR email = ?",
            (username_or_email.strip(), username_or_email.strip()),
        ).fetchone()
    finally:
        conn.close()

    from database import verify_password

    if row is None:
        # Same message and (about) the same time as a wrong password, so the form cannot be used to find out
        # which usernames/emails are registered.
        verify_password(password, _dummy_hash())
        return None, LOGIN_FAILED

    used_reset = False
    if not verify_password(password, row["password_hash"]):
        # A valid, unexpired one-time password from "Forgot password" also works.
        if _reset_password_matches(db_path, row["id"], password):
            used_reset = True
        else:
            return None, LOGIN_FAILED

    # Block suspended accounts (checked AFTER password verification)
    if row["account_status"] != "active":
        return None, "This account has been suspended. Contact an administrator."

    if used_reset:
        _consume_reset(db_path, row["id"])   # single use; the user must now choose a new password
        row = _fresh_row(db_path, row["id"]) or row

    return _row_to_user(row), None


def get_user_by_id(db_path, user_id):
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def get_user_by_username(db_path, username):
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def user_to_session(user: User) -> dict:
    """Convert a User model into the plain dict stored in session state."""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
    }


def count_users(db_path) -> int:
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Forgot password: a ONE-TIME password is emailed. The old password keeps working until the
# new one is used, so nobody can lock another user out just by typing their email address.
# ---------------------------------------------------------------------------
RESET_MINUTES = 30                 # how long the emailed password stays valid
RESET_COOLDOWN_MINUTES = 10        # one request per account per this many minutes
_TEMP_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"      # no look-alike letters (l, I, O, 0 ...)
_TEMP_DIGITS = "23456789"


def generate_temp_password(length: int = 12) -> str:
    """Random password that satisfies the password policy (letters + digits), without look-alike characters."""
    import secrets
    chars = [secrets.choice(_TEMP_ALPHABET) for _ in range(length - 3)] + [secrets.choice(_TEMP_DIGITS) for _ in range(3)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _reset_email(full_name: str, password: str):
    text = (
        f"Hello {full_name},\n\nWe received a request to reset your PeerLearn password.\n"
        f"Your one-time temporary password is:\n\n    {password}\n\n"
        f"It works once and expires in {RESET_MINUTES} minutes. Sign in with it and you will be asked to choose "
        "your own password right away.\n"
        "If you did not ask for this, just ignore this email: your current password still works.\n\n"
        f"مرحباً {full_name}،\nطلبت إعادة تعيين كلمة المرور على PeerLearn.\n"
        f"كلمة المرور المؤقتة (تعمل مرة واحدة وتنتهي بعد {RESET_MINUTES} دقيقة): {password}\n"
        "ادخل بها وهتطلب منك المنصة اختيار كلمة مرور جديدة فوراً. لو ماطلبتش ده، تجاهل الرسالة وكلمة مرورك الحالية لسه شغالة.\n"
    )
    import html as _html
    name, pw = _html.escape(full_name), _html.escape(password)
    html = (
        f"<div style='font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px;border:1px solid #ddd;border-radius:14px'>"
        f"<h2 style='margin:0 0 8px'>PeerLearn</h2><p>Hello {name},</p>"
        f"<p>We received a request to reset your password. Your one-time temporary password is:</p>"
        f"<p style='font-size:22px;font-weight:700;letter-spacing:1px;background:#f4f1ea;padding:12px 16px;border-radius:10px;"
        f"text-align:center;font-family:Consolas,monospace'>{pw}</p>"
        f"<p>It works once and expires in {RESET_MINUTES} minutes. Sign in with it and you will be asked to choose your own "
        f"password right away. If you did not request this, ignore this email: your current password still works.</p>"
        f"<hr style='border:0;border-top:1px solid #eee'>"
        f"<div dir='rtl' style='text-align:right'><p>مرحباً {name}،</p><p>كلمة المرور المؤقتة موضحة فوق وتعمل مرة واحدة "
        f"وتنتهي بعد {RESET_MINUTES} دقيقة. ادخل بها وهتختار كلمة مرور جديدة فوراً. لو ماطلبتش ده، تجاهل الرسالة "
        f"وكلمة مرورك الحالية لسه شغالة.</p></div></div>"
    )
    return "PeerLearn: your temporary password", text, html


def _fresh_row(db_path, user_id):
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    finally:
        conn.close()


def _reset_password_matches(db_path, user_id, password) -> bool:
    """True when `password` is the user's emailed one-time password and it has not expired."""
    from database import verify_password
    conn = get_connection(db_path)
    try:
        fresh = conn.execute(
            "SELECT reset_hash FROM users WHERE id = ? AND reset_hash IS NOT NULL "
            "AND reset_expires > datetime('now')", (user_id,)).fetchone()
    finally:
        conn.close()
    return bool(fresh and verify_password(password, fresh["reset_hash"]))


def _consume_reset(db_path, user_id):
    conn = get_connection(db_path)
    try:
        conn.execute("UPDATE users SET reset_hash = NULL, reset_expires = NULL, must_change_password = 1 "
                     "WHERE id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()


def request_password_reset(db_path, email):
    """Email a one-time temporary password to the account owner.

    Returns one of:
      "invalid_email"  the address is malformed
      "not_configured" the server has no SMTP settings (nothing was changed)
      "sent"           the same answer for existing and unknown addresses, so the form cannot be used to
                       discover which emails have accounts. Requests for the same account are limited to
                       one per RESET_COOLDOWN_MINUTES; nothing is stored unless the email was really sent,
                       and the current password is never changed by a request.
    """
    from datetime import datetime, timedelta, timezone
    from services import email_service
    error = validate_email(email or "")
    if error:
        return "invalid_email"
    if not email_service.get_email_status()["configured"]:
        return "not_configured"
    email = email.strip()
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT id, full_name, email, account_status, reset_requested_at FROM users WHERE email = ?",
                           (email,)).fetchone()
    finally:
        conn.close()                 # released BEFORE the slow mail send: a pooled PostgreSQL connection must not wait on SMTP
    if row is None or row["account_status"] != "active":
        return "sent"
    if row["reset_requested_at"]:
        last = datetime.strptime(row["reset_requested_at"], "%Y-%m-%d %H:%M:%S")
        if datetime.now(timezone.utc).replace(tzinfo=None) - last < timedelta(minutes=RESET_COOLDOWN_MINUTES):
            return "sent"                                    # silently throttled
    password = generate_temp_password()
    subject, text, html = _reset_email(row["full_name"], password)
    ok, _ = email_service.send_email(row["email"], subject, text, html)
    if ok:
        conn = get_connection(db_path)
        try:
            conn.execute("UPDATE users SET reset_hash = ?, reset_expires = datetime('now', ?), "
                         "reset_requested_at = datetime('now') WHERE id = ?",
                         (hash_password(password), f"+{RESET_MINUTES} minutes", row["id"]))
            conn.commit()
        finally:
            conn.close()
    return "sent"


def must_change_password(db_path, user_id) -> bool:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT must_change_password FROM users WHERE id = ?", (user_id,)).fetchone()
        return bool(row and row["must_change_password"])
    finally:
        conn.close()


def set_new_password_after_reset(db_path, user_id, new_password):
    """Choose a permanent password after signing in with a temporary one. Returns an error message or None."""
    if error := validate_password(new_password):
        return error
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT must_change_password FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None or not row["must_change_password"]:
            return "Nothing to change."
        conn.execute("UPDATE users SET password_hash = ?, must_change_password = 0, reset_hash = NULL, "
                     "reset_expires = NULL WHERE id = ?", (hash_password(new_password), user_id))
        conn.commit()
        return None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# First administrator for hosts without a shell (Streamlit Community Cloud, ...)
# ---------------------------------------------------------------------------
def ensure_bootstrap_admin(db_path=None):
    """Create the first admin from PEERLEARN_ADMIN_USERNAME / _EMAIL / _PASSWORD (/ _NAME) when no admin exists.

    Returns (status, error): status is "created", "exists" (an admin is already there), or "skipped" (variables
    not set or invalid; `error` says why when they are invalid). The password is never logged or returned.
    """
    username = os.environ.get("PEERLEARN_ADMIN_USERNAME", "").strip()
    email = os.environ.get("PEERLEARN_ADMIN_EMAIL", "").strip()
    password = os.environ.get("PEERLEARN_ADMIN_PASSWORD", "")
    if not (username and email and password):
        return "skipped", None
    full_name = os.environ.get("PEERLEARN_ADMIN_NAME", "").strip() or "Administrator"
    conn = get_connection(db_path)
    try:
        if conn.execute("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1").fetchone():
            return "exists", None
        for error in (validate_username(username), validate_email(email),
                      validate_full_name(full_name), validate_password(password)):
            if error:
                return "skipped", f"PEERLEARN_ADMIN_* settings are invalid: {error}"
        if conn.execute("SELECT 1 FROM users WHERE username = ? OR email = ?", (username, email)).fetchone():
            return "skipped", "PEERLEARN_ADMIN_USERNAME or PEERLEARN_ADMIN_EMAIL belongs to an existing non-admin account."
        conn.execute("INSERT INTO users (username, email, password_hash, full_name, role) VALUES (?, ?, ?, ?, 'admin')",
                     (username, email, hash_password(password), full_name))
        conn.commit()
        return "created", None
    finally:
        conn.close()
