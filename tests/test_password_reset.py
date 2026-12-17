"""Forgot password: one-time password by email, no lock-out, anti-enumeration, cooldown, expiry, forced change."""
import smtplib

import pytest

from database import get_connection, hash_password, init_db, verify_password
from services import auth_service, email_service, profile_service


class FakeSMTP:
    sent, fail_login = [], False

    def __init__(self, host, port, timeout=None, context=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        if FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "reset.db"
    init_db(path)
    conn = get_connection(path)
    conn.execute("INSERT INTO users (id, username, email, password_hash, full_name, role) VALUES (1,'sara','sara@example.com',?,'Sara Ali','student')",
                 (hash_password("OldPassw0rd"),))
    conn.execute("INSERT INTO users (id, username, email, password_hash, full_name, role, account_status) VALUES (2,'bob','bob@example.com',?,'Bob','student','suspended')",
                 (hash_password("OldPassw0rd"),))
    conn.commit()
    conn.close()
    for key, value in {"SMTP_HOST": "smtp.test", "SMTP_PORT": "587", "SMTP_USER": "app@test", "SMTP_PASSWORD": "pw",
                       "SMTP_FROM": "PeerLearn <app@test>"}.items():
        monkeypatch.setenv(key, value)
    FakeSMTP.sent, FakeSMTP.fail_login = [], False
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    return path


def _old_password_works(db):
    conn = get_connection(db)
    h = conn.execute("SELECT password_hash FROM users WHERE id=1").fetchone()[0]
    conn.close()
    return verify_password("OldPassw0rd", h)


def _temp_from_mail():
    body = FakeSMTP.sent[0].get_body(("plain",)).get_content()
    return next(line.strip() for line in body.splitlines() if line.startswith("    "))


def test_reset_emails_a_one_time_password_and_forces_a_change(db):
    assert auth_service.request_password_reset(db, "SARA@example.com") == "sent"      # case-insensitive
    assert len(FakeSMTP.sent) == 1
    msg = FakeSMTP.sent[0]
    assert msg["To"] == "sara@example.com" and "temporary password" in msg["Subject"]
    temp = _temp_from_mail()
    assert auth_service.validate_password(temp) is None
    assert _old_password_works(db)                       # requesting a reset never changes the password
    assert auth_service.login_user(db, "sara", "OldPassw0rd")[1] is None      # nobody can be locked out
    user, error = auth_service.login_user(db, "sara", temp)
    assert error is None and auth_service.must_change_password(db, user.id)
    assert auth_service.login_user(db, "sara", temp)[1]                       # single use: second attempt fails
    assert auth_service.set_new_password_after_reset(db, user.id, "short") is not None
    assert auth_service.set_new_password_after_reset(db, user.id, "BrandNew123") is None
    assert not auth_service.must_change_password(db, user.id)
    assert auth_service.login_user(db, "sara", "BrandNew123")[1] is None
    assert auth_service.set_new_password_after_reset(db, user.id, "Another12345") == "Nothing to change."   # not a back door


def test_expired_temporary_password_is_rejected(db):
    auth_service.request_password_reset(db, "sara@example.com")
    temp = _temp_from_mail()
    conn = get_connection(db)
    conn.execute("UPDATE users SET reset_expires = datetime('now', '-1 minutes') WHERE id = 1")
    conn.commit()
    conn.close()
    assert auth_service.login_user(db, "sara", temp)[1]
    assert auth_service.login_user(db, "sara", "OldPassw0rd")[1] is None


def test_suspended_account_cannot_use_a_temporary_password(db):
    conn = get_connection(db)
    conn.execute("UPDATE users SET reset_hash = ?, reset_expires = datetime('now', '+10 minutes') WHERE id = 2",
                 (hash_password("Temp12345x"),))
    conn.commit()
    conn.close()
    assert "suspended" in auth_service.login_user(db, "bob", "Temp12345x")[1]


def test_unknown_suspended_and_invalid_addresses_do_not_leak_or_send(db):
    assert auth_service.request_password_reset(db, "nobody@example.com") == "sent"       # same answer as a real account
    assert auth_service.request_password_reset(db, "bob@example.com") == "sent"          # suspended account
    assert auth_service.request_password_reset(db, "not-an-email") == "invalid_email"
    assert FakeSMTP.sent == [] and _old_password_works(db)


def test_cooldown_blocks_repeated_requests_silently(db):
    auth_service.request_password_reset(db, "sara@example.com")
    assert auth_service.request_password_reset(db, "sara@example.com") == "sent"
    assert len(FakeSMTP.sent) == 1


def test_password_is_untouched_when_the_email_cannot_be_sent(db):
    FakeSMTP.fail_login = True
    assert auth_service.request_password_reset(db, "sara@example.com") == "sent"
    assert FakeSMTP.sent == [] and _old_password_works(db)
    assert not auth_service.must_change_password(db, 1)
    conn = get_connection(db)
    assert conn.execute("SELECT reset_hash FROM users WHERE id = 1").fetchone()[0] is None   # nothing stored
    conn.close()


def test_not_configured_changes_nothing(db, monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setattr(email_service, "_env", lambda name, default="": "" if name.startswith("SMTP_") else default)
    assert auth_service.request_password_reset(db, "sara@example.com") == "not_configured"
    assert _old_password_works(db)


def test_normal_password_change_clears_the_forced_flag(db):
    conn = get_connection(db)
    conn.execute("UPDATE users SET must_change_password=1 WHERE id=1")
    conn.commit()
    conn.close()
    assert profile_service.change_password(db, 1, "OldPassw0rd", "Fresh12345") is None
    assert not auth_service.must_change_password(db, 1)


def test_send_email_error_codes(db):
    FakeSMTP.fail_login = True
    assert email_service.send_email("a@b.io", "s", "t") == (False, "auth")
    FakeSMTP.fail_login = False
    assert email_service.send_email("a@b.io", "s", "t") == (True, "")
    assert email_service.send_email("a@b.io\nBcc: x@y.io", "s", "t") == (False, "rejected")     # header injection refused


def test_old_peerlearn_smtp_names_still_configure_email(db, monkeypatch):
    for key in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PEERLEARN_SMTP_HOST", "smtp.alias")
    monkeypatch.setenv("PEERLEARN_SMTP_FROM", "PeerLearn <alias@test>")
    monkeypatch.setenv("PEERLEARN_SMTP_USERNAME", "alias@test")
    monkeypatch.setenv("PEERLEARN_SMTP_PASSWORD", "pw")
    status = email_service.get_email_status()
    assert status["configured"] and status["host"] == "smtp.alias" and status["has_login"]
    assert auth_service.request_password_reset(db, "sara@example.com") == "sent" and len(FakeSMTP.sent) == 1
