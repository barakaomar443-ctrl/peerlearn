"""
Password hashing and verification helpers.

Wraps bcrypt so the rest of the app never touches raw hashing details.
The actual implementations live in database.py so tests can import one place;
these re-exports keep the utils API tidy.
"""

from database import BCRYPT_ROUNDS, hash_password, verify_password

__all__ = ["hash_password", "verify_password", "BCRYPT_ROUNDS"]
