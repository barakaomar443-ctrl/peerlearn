"""Regression tests for persisted customization and optional notifications."""

import sqlite3

from database import get_connection
from services import notification_service, profile_service


def user_id(db, username):
    conn = get_connection(db)
    try:
        return conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()[0]
    finally:
        conn.close()


def test_profile_customization_and_dark_mode_persist(seeded_db):
    uid = user_id(seeded_db, "sara_student")
    actor = {"id": uid, "role": "student"}
    values = {
        "full_name": "Sara Updated", "bio": "Learning in public", "university": "North Campus",
        "major": "Computer Science", "interests": "Databases", "skills": "Python",
        "avatar": "book", "profile_public": False, "dark_mode": True,
    }
    assert profile_service.update_customization(seeded_db, uid, values, actor) is None
    profile = profile_service.get_profile(seeded_db, uid)
    assert profile["full_name"] == "Sara Updated"
    assert profile["bio"] == "Learning in public"
    assert profile["avatar"] == "book"
    assert profile["profile_public"] == 0
    assert profile["dark_mode"] == 1


def test_profile_customization_blocks_other_users_and_invalid_avatar(seeded_db):
    uid = user_id(seeded_db, "sara_student")
    attacker = {"id": user_id(seeded_db, "omar_explainer"), "role": "explainer"}
    values = {"full_name": "Changed", "avatar": "not-an-avatar"}
    assert "only edit your own" in profile_service.update_customization(seeded_db, uid, values, attacker).lower()
    assert "valid profile avatar" in profile_service.update_customization(
        seeded_db, uid, values, {"id": uid, "role": "student"}
    ).lower()


def test_optional_email_requires_explicit_opt_in_and_category(monkeypatch, seeded_db):
    uid = user_id(seeded_db, "omar_explainer")
    sent = []
    monkeypatch.setenv("PEERLEARN_SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("PEERLEARN_SMTP_FROM", "peerlearn@example.test")
    monkeypatch.setattr(notification_service, "_send_email", lambda address, msg: sent.append((address, msg)) or True)

    notification_service.notify(seeded_db, uid, "first", category="rating")
    assert sent == []
    prefs = {key: True for key in ("notify_ratings", "notify_comments", "notify_replies", "notify_groups", "email_enabled")}
    assert profile_service.update_notification_preferences(seeded_db, uid, prefs, {"id": uid}) is None
    notification_service.notify(seeded_db, uid, "second", category="rating")
    assert len(sent) == 1 and sent[0][0] == "omar@peerlearn.local"

    prefs["notify_ratings"] = False
    profile_service.update_notification_preferences(seeded_db, uid, prefs, {"id": uid})
    notification_service.notify(seeded_db, uid, "suppressed", category="rating")
    assert len(sent) == 1
    assert "second" in [item["message"] for item in notification_service.list_notifications(seeded_db, uid)]
    assert "suppressed" not in [item["message"] for item in notification_service.list_notifications(seeded_db, uid)]


def test_backup_restore_validates_and_preserves_pre_restore_copy(tmp_path, monkeypatch):
    import scripts.backup_db as backup_db
    from database import init_db

    active = tmp_path / "active.db"
    backup_file = tmp_path / "snapshot.db"
    init_db(active)
    for path, username in ((active, "active_user"),):
        conn = sqlite3.connect(path)
        conn.execute(
            "INSERT INTO users (username,email,password_hash,full_name,role) VALUES (?,?,?,?,?)",
            (username, username + "@example.test", "not-used-in-this-test", username, "student"),
        )
        conn.commit()
        conn.close()

    monkeypatch.setattr(backup_db, "DB_PATH", active)
    backup_db.backup(backup_file)
    conn = sqlite3.connect(active)
    conn.execute(
        "INSERT INTO users (username,email,password_hash,full_name,role) VALUES (?,?,?,?,?)",
        ("added_later", "later@example.test", "not-used-in-this-test", "Later", "student"),
    )
    conn.commit()
    conn.close()
    assert backup_db.restore(backup_file, confirmation="YES") is True
    conn = sqlite3.connect(active)
    try:
        names = {row[0] for row in conn.execute("SELECT username FROM users")}
    finally:
        conn.close()
    assert names == {"active_user"}  # backup snapshot predates the changed source DB
    assert list(tmp_path.glob("active_pre_restore_*.db"))

    invalid = tmp_path / "not-a-peerlearn.db"
    invalid.write_bytes(b"not sqlite")
    try:
        backup_db.restore(invalid, confirmation="YES")
    except ValueError as exc:
        assert "valid PeerLearn database" in str(exc)
    else:
        raise AssertionError("invalid backup should be rejected")


def test_first_admin_provisioning_and_duplicate_admin_refusal(monkeypatch, tmp_path):
    import scripts.create_admin as bootstrap
    import database

    path = tmp_path / "bootstrap.db"
    database.init_db(path)
    monkeypatch.setattr(bootstrap, "init_db", lambda: database.init_db(path))
    monkeypatch.setattr(bootstrap, "get_connection", lambda _path=None: database.get_connection(path))
    answers = iter(("first_admin", "first@example.test", "First Admin"))
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    passwords = iter(("SafePass123", "SafePass123"))
    monkeypatch.setattr(bootstrap.getpass, "getpass", lambda _prompt="": next(passwords))
    bootstrap.main()
    conn = database.get_connection(path)
    try:
        row = conn.execute("SELECT role,password_hash FROM users WHERE username='first_admin'").fetchone()
        assert row["role"] == "admin"
        assert database.verify_password("SafePass123", row["password_hash"])
    finally:
        conn.close()
    try:
        bootstrap.main()
    except ValueError as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("duplicate bootstrap admin should be refused")
