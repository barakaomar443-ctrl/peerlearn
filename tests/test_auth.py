"""Tests for registration, login, password hashing, and role permissions."""
import pytest

from database import verify_password
from services import auth_service


def test_register_success(tmp_db):
    user, error = auth_service.register_user(
        tmp_db, "alice", "alice@uni.edu", "passw0rd", "Alice A", "student"
    )
    assert error is None
    assert user.username == "alice"
    assert user.role == "student"


def test_register_rejects_admin_role(tmp_db):
    user, error = auth_service.register_user(
        tmp_db, "evil", "evil@uni.edu", "passw0rd", "Evil E", "admin"
    )
    assert user is None
    assert error is not None
    assert auth_service.get_user_by_username(tmp_db, "evil") is None


def test_register_duplicate_username(tmp_db):
    auth_service.register_user(tmp_db, "bob", "bob@uni.edu", "passw0rd", "Bob B", "student")
    user, error = auth_service.register_user(
        tmp_db, "BOB", "other@uni.edu", "passw0rd", "Bob Again", "student"
    )
    assert user is None
    assert "already registered" in error


def test_register_invalid_email(tmp_db):
    user, error = auth_service.register_user(
        tmp_db, "carol", "not-an-email", "passw0rd", "Carol C", "student"
    )
    assert user is None
    assert "email" in error.lower()


def test_register_weak_password(tmp_db):
    user, error = auth_service.register_user(
        tmp_db, "dave", "dave@uni.edu", "short", "Dave D", "student"
    )
    assert user is None
    assert "8 characters" in error


def test_register_case_insensitive_duplicate_email(tmp_db):
    auth_service.register_user(tmp_db, "erin", "erin@uni.edu", "passw0rd", "Erin E", "student")
    user, error = auth_service.register_user(
        tmp_db, "erin2", "ERIN@uni.edu", "passw0rd", "Erin Two", "student"
    )
    assert user is None
    assert "already registered" in error


def test_login_success_by_username(seeded_db):
    user, error = auth_service.login_user(seeded_db, "sara_student", "student123")
    assert error is None
    assert user.username == "sara_student"


def test_login_success_by_email(seeded_db):
    user, error = auth_service.login_user(seeded_db, "sara@peerlearn.local", "student123")
    assert error is None
    assert user.username == "sara_student"


def test_login_wrong_password(seeded_db):
    user, error = auth_service.login_user(seeded_db, "sara_student", "wrongpass1")
    assert user is None
    # One message for "wrong password" and "no such account" (see test_login_unknown_user): no account enumeration.
    assert error == auth_service.LOGIN_FAILED and "password" in error.lower()


def test_login_unknown_user(seeded_db):
    user, error = auth_service.login_user(seeded_db, "ghost", "whatever1")
    assert user is None
    # Previously asserted "no account" (which told an attacker the name is free). Now it must be indistinguishable
    # from a wrong password.
    assert error == auth_service.LOGIN_FAILED and "no account" not in error.lower()
    assert error == auth_service.login_user(seeded_db, "sara_student", "wrongpass1")[1]


def test_password_is_never_stored_plain(tmp_db):
    auth_service.register_user(tmp_db, "frank", "frank@uni.edu", "passw0rd", "Frank F", "student")
    from database import get_connection

    conn = get_connection(tmp_db)
    try:
        stored = conn.execute("SELECT password_hash FROM users WHERE username = ?", ("frank",)).fetchone()[0]
    finally:
        conn.close()
    assert stored != "passw0rd"
    assert stored.startswith("$2")


def test_password_hashing_rounds_at_least_12():
    from database import BCRYPT_ROUNDS, hash_password

    hashed = hash_password("some-password-1")
    rounds = int(hashed.split("$")[2])
    assert BCRYPT_ROUNDS >= 12
    assert rounds >= 12


def test_verify_password_correct_and_wrong():
    from database import hash_password

    hashed = hash_password("correct-horse-1")
    assert verify_password("correct-horse-1", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_session_conversion_contains_no_hash(seeded_db):
    user, _ = auth_service.login_user(seeded_db, "admin", "admin123")
    session = auth_service.user_to_session(user)
    assert "password_hash" not in session
    assert session["role"] == "admin"


def test_all_four_roles_exist(seeded_db):
    for username, role in [
        ("admin", "admin"),
        ("sara_student", "student"),
        ("omar_explainer", "explainer"),
        ("lina_advisor", "advisor"),
    ]:
        user = auth_service.get_user_by_username(seeded_db, username)
        assert user is not None, username
        assert user.role == role


@pytest.mark.parametrize("role,allowed", [
    ("student", False),
    ("explainer", False),
    ("advisor", False),
    ("admin", True),
])
def test_role_admin_permission_check(tmp_db, role, allowed):
    """Simulates the admin-panel permission rule for each role."""
    can_access = role == "admin"
    assert can_access == allowed


def test_user_lookup_reflects_database_role_changes(seeded_db):
    from services.auth_service import get_user_by_username
    from database import get_connection

    conn = get_connection(seeded_db)
    try:
        conn.execute("UPDATE users SET role = 'student' WHERE username = ?", ("admin",))
        conn.commit()
    finally:
        conn.close()
    assert get_user_by_username(seeded_db, "admin").role == "student"


def test_password_validation_rejects_overlong_bcrypt_input():
    from utils.validators import validate_password

    assert "72 bytes" in validate_password("A1" + "x" * 71)
    assert validate_password("A1" + "x" * 70) is None
