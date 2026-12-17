#!/usr/bin/env python3
"""Create the initial PeerLearn administrator on a fresh database.

Run with the production PEERLEARN_DB_PATH in the environment. This script
never creates or prints a password and refuses to run once an admin exists.
"""
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from database import get_connection, hash_password, init_db  # noqa: E402
from utils.validators import validate_email, validate_full_name, validate_password, validate_username  # noqa: E402


def main():
    init_db()
    conn = get_connection(None)
    try:
        if conn.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            raise ValueError("An administrator already exists; refusing to create another bootstrap admin.")
    finally:
        conn.close()
    username = input("Admin username: ").strip()
    email = input("Admin email: ").strip()
    full_name = input("Admin display name: ").strip()
    password = getpass.getpass("Admin password (8+ chars, letters and numbers): ")
    confirmation = getpass.getpass("Confirm password: ")
    for error in (validate_username(username), validate_email(email), validate_full_name(full_name), validate_password(password)):
        if error:
            raise ValueError(error)
    if password != confirmation:
        raise ValueError("Passwords do not match.")

    conn = get_connection(None)
    try:
        if conn.execute("SELECT 1 FROM users WHERE username=? OR email=?", (username, email)).fetchone():
            raise ValueError("That username or email is already registered.")
        conn.execute(
            "INSERT INTO users (username,email,password_hash,full_name,role) VALUES (?,?,?,?, 'admin')",
            (username, email, hash_password(password), full_name),
        )
        conn.commit()
        print(f"Administrator account '{username}' created in {Path(__import__('database').DB_PATH)}")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyboardInterrupt) as exc:
        print(f"Admin provisioning failed: {exc or 'cancelled'}", file=sys.stderr)
        sys.exit(1)
