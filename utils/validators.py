"""
Input validation helpers.

Every service-layer function validates its inputs through these helpers
before touching the database, so bad data never gets stored.
"""

import re

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ALLOWED_ROLES = ("student", "explainer", "advisor")  # admin can never self-register


def validate_username(username: str) -> str | None:
    """Return an error message, or None if the username is valid."""
    if not username or not username.strip():
        return "Username is required."
    if not USERNAME_RE.match(username.strip()):
        return "Username must be 3-30 characters: letters, numbers, or underscores."
    return None


def validate_email(email: str) -> str | None:
    if not email or not email.strip():
        return "Email is required."
    if not EMAIL_RE.match(email.strip()):
        return "Please enter a valid email address."
    return None


def validate_password(password: str) -> str | None:
    if not password:
        return "Password is required."
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password.encode("utf-8")) > 72:
        return "Password must be 72 bytes or fewer (bcrypt limit)."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one number."
    return None


def validate_full_name(full_name: str) -> str | None:
    if not full_name or not full_name.strip():
        return "Full name is required."
    if len(full_name.strip()) > 100:
        return "Full name must be 100 characters or fewer."
    return None


def validate_role(role: str, allow_admin: bool = False) -> str | None:
    allowed = ALLOWED_ROLES + (("admin",) if allow_admin else ())
    if role not in allowed:
        return "Invalid role selection."
    return None


def validate_subject_name(name: str) -> str | None:
    if not name or not name.strip():
        return "Subject name is required."
    if len(name.strip()) > 100:
        return "Subject name must be 100 characters or fewer."
    return None


def validate_explanation_title(title: str) -> str | None:
    if not title or not title.strip():
        return "Title is required."
    if len(title.strip()) > 150:
        return "Title must be 150 characters or fewer."
    return None


def validate_explanation_content(content: str) -> str | None:
    if not content or not content.strip():
        return "Explanation content is required."
    return None


def validate_rating(score: int) -> str | None:
    if not isinstance(score, int) or score < 1 or score > 5:
        return "Rating must be between 1 and 5 stars."
    return None
