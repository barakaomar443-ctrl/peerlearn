"""First administrator created from environment settings (for hosts without a shell)."""
import pytest

from database import get_connection
from services import auth_service

VARS = ("PEERLEARN_ADMIN_USERNAME", "PEERLEARN_ADMIN_EMAIL", "PEERLEARN_ADMIN_PASSWORD", "PEERLEARN_ADMIN_NAME")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in VARS:
        monkeypatch.delenv(name, raising=False)


def _set(monkeypatch, **kw):
    defaults = {"PEERLEARN_ADMIN_USERNAME": "boss", "PEERLEARN_ADMIN_EMAIL": "boss@example.com",
                "PEERLEARN_ADMIN_PASSWORD": "Str0ngPass99"}
    defaults.update(kw)
    for key, value in defaults.items():
        monkeypatch.setenv(key, value)


def test_skipped_when_variables_are_missing(tmp_db):
    assert auth_service.ensure_bootstrap_admin(tmp_db) == ("skipped", None)
    assert auth_service.count_users(tmp_db) == 0


def test_creates_admin_once_and_the_password_works(tmp_db, monkeypatch):
    _set(monkeypatch)
    assert auth_service.ensure_bootstrap_admin(tmp_db) == ("created", None)
    assert auth_service.ensure_bootstrap_admin(tmp_db) == ("exists", None)          # idempotent on every rerun
    user, error = auth_service.login_user(tmp_db, "boss", "Str0ngPass99")
    assert error is None and user.role == "admin"
    conn = get_connection(tmp_db)
    assert conn.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0] == 1
    conn.close()


def test_never_adds_a_second_admin_when_one_exists(tmp_db, monkeypatch):
    _set(monkeypatch)
    auth_service.ensure_bootstrap_admin(tmp_db)
    _set(monkeypatch, PEERLEARN_ADMIN_USERNAME="other", PEERLEARN_ADMIN_EMAIL="other@example.com")
    assert auth_service.ensure_bootstrap_admin(tmp_db)[0] == "exists"
    assert auth_service.count_users(tmp_db) == 1


def test_weak_password_is_rejected_without_creating_anything(tmp_db, monkeypatch):
    _set(monkeypatch, PEERLEARN_ADMIN_PASSWORD="short")
    status, error = auth_service.ensure_bootstrap_admin(tmp_db)
    assert status == "skipped" and error and "short" not in error
    assert auth_service.count_users(tmp_db) == 0
