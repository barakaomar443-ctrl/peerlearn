"""Login/registration/reset hardening found in the application review."""
import pytest

import database
from services import auth_service, email_service


def _register(db, name="sara", email="sara@example.com", pw="Passw0rdOK"):
    user, error = auth_service.register_user(db, name, email, pw, "Sara Ali", "student")
    assert error is None
    return user


def test_unknown_account_and_wrong_password_look_identical(tmp_db):
    _register(tmp_db)
    unknown = auth_service.login_user(tmp_db, "ghost", "Whatever123")
    wrong = auth_service.login_user(tmp_db, "sara", "Whatever123")
    assert unknown == (None, auth_service.LOGIN_FAILED) and wrong == (None, auth_service.LOGIN_FAILED)
    assert "No account" not in unknown[1] and "password" in unknown[1]


def test_unknown_account_still_pays_for_a_password_check(tmp_db, monkeypatch):
    """Without this the response time tells an attacker which usernames exist (about 280 ms vs 1 ms)."""
    calls = []
    real = database.verify_password
    monkeypatch.setattr(database, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    auth_service.login_user(tmp_db, "ghost", "Whatever123")
    assert len(calls) == 1 and calls[0].startswith("$2")


def test_correct_login_and_reasons_that_are_not_enumeration_still_work(tmp_db):
    _register(tmp_db)
    assert auth_service.login_user(tmp_db, "SARA", "Passw0rdOK")[1] is None             # case-insensitive username
    assert auth_service.login_user(tmp_db, "sara@example.com", "Passw0rdOK")[1] is None
    assert auth_service.login_user(tmp_db, "", "x")[1] and auth_service.login_user(tmp_db, "sara", "")[1]
    assert auth_service.login_user(tmp_db, "sara", "a1" * 60)[1] == auth_service.LOGIN_FAILED   # >72 bytes: no crash


def test_double_submit_registration_race_gives_the_normal_message_not_a_crash(tmp_db, monkeypatch):
    _register(tmp_db)
    real = auth_service.get_connection

    class Racy:
        """Hides the existing user from the pre-check, like a second tab that checked a moment earlier."""
        def __init__(self, conn):
            self._c = conn

        def __getattr__(self, name):
            return getattr(self._c, name)

        def execute(self, sql, params=()):
            if sql.lstrip().startswith("SELECT id FROM users WHERE username"):
                class Nobody:
                    def fetchone(self):
                        return None
                return Nobody()
            return self._c.execute(sql, params)

    monkeypatch.setattr(auth_service, "get_connection", lambda p=None: Racy(real(p)))
    user, error = auth_service.register_user(tmp_db, "sara", "sara@example.com", "Passw0rdOK", "Sara Ali", "student")
    assert user is None and error == "That username or email is already registered."
    monkeypatch.setattr(auth_service, "get_connection", real)
    assert auth_service.count_users(tmp_db) == 1


def test_other_database_errors_are_not_swallowed_by_the_registration_guard():
    assert not auth_service._is_integrity_error(RuntimeError("x"))

    class UniqueViolation(Exception):
        pass
    assert auth_service._is_integrity_error(UniqueViolation())


def test_reset_request_releases_its_database_connection_before_talking_to_the_mail_server(tmp_db, monkeypatch):
    """With the PostgreSQL pool (5 connections) a connection held during a slow SMTP call would starve the site."""
    _register(tmp_db)
    real = auth_service.get_connection
    open_connections = []

    class Counted:
        def __init__(self, conn):
            self._c = conn
            open_connections.append(self)

        def __getattr__(self, name):
            return getattr(self._c, name)

        def close(self):
            open_connections.remove(self)
            return self._c.close()

    monkeypatch.setattr(auth_service, "get_connection", lambda p=None: Counted(real(p)))
    monkeypatch.setattr(email_service, "get_email_status", lambda: {"configured": True})
    seen = []
    monkeypatch.setattr(email_service, "send_email", lambda *a, **k: seen.append(len(open_connections)) or (True, ""))
    assert auth_service.request_password_reset(tmp_db, "sara@example.com") == "sent"
    assert seen == [0] and open_connections == []
    monkeypatch.setattr(auth_service, "get_connection", real)
    # and the one-time password really was stored after the send
    conn = real(tmp_db)
    assert conn.execute("SELECT reset_hash FROM users WHERE username='sara'").fetchone()[0]
    conn.close()


def test_failed_send_stores_nothing_and_keeps_the_cooldown_free(tmp_db, monkeypatch):
    _register(tmp_db)
    monkeypatch.setattr(email_service, "get_email_status", lambda: {"configured": True})
    monkeypatch.setattr(email_service, "send_email", lambda *a, **k: (False, "timeout"))
    assert auth_service.request_password_reset(tmp_db, "sara@example.com") == "sent"
    conn = database.get_connection(tmp_db)
    row = conn.execute("SELECT reset_hash, reset_requested_at FROM users WHERE username='sara'").fetchone()
    conn.close()
    assert row[0] is None and row[1] is None
