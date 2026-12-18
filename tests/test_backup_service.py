import hashlib
import sqlite3
import zipfile

import pytest

from database import get_connection
from services import auth_service, backup_service, file_service, group_service

pytestmark = pytest.mark.sqlite_only


def _make_data(db):
    user, _ = auth_service.register_user(db, "backupuser", "b@example.com", "Passw0rd!x", "Backup User", "student")
    group, _ = group_service.create_group(db, "Backup group", "d", None, user.id)
    group_service.post_message(db, group["id"], {"id": user.id, "role": "student"}, "hi",
                               files=[("notes.txt", b"important lecture notes")])
    return user, group


def test_backup_is_complete_verified_and_read_only(tmp_db, tmp_path):
    user, group = _make_data(tmp_db)
    before = {t: get_connection(tmp_db).execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("users", "study_groups", "group_messages")}
    stored = list(file_service.uploads_root(tmp_db).rglob("*.*")) or list(file_service.uploads_root(tmp_db).rglob("*"))
    sha_before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in stored if p.is_file()}

    zip_path = backup_service.create_full_backup(tmp_db, dest_dir=tmp_path)
    result = backup_service.verify_backup(zip_path)
    assert result["ok"], result["problems"]
    assert result["table_counts"]["users"] == 1 and result["files"] == 1

    # the live data is untouched
    after = {t: get_connection(tmp_db).execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in before}
    assert after == before
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in stored if p.is_file()} == sha_before

    # password hashes are preserved so users can still log in after a restore
    restored = backup_service.restore_to_folder(zip_path, tmp_path / "restored")
    conn = sqlite3.connect(str(restored / "peerlearn.db"))
    assert conn.execute("SELECT password_hash FROM users WHERE username='backupuser'").fetchone()[0].startswith("$2")
    conn.close()
    assert (restored / "uploads").exists()


def test_tampering_is_detected(tmp_db, tmp_path):
    _make_data(tmp_db)
    zip_path = backup_service.create_full_backup(tmp_db, dest_dir=tmp_path)
    broken = tmp_path / "broken.zip"
    with zipfile.ZipFile(zip_path) as src, zipfile.ZipFile(broken, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename.startswith("uploads/"):
                data = b"tampered"
            dst.writestr(item, data)
    result = backup_service.verify_backup(broken)
    assert not result["ok"] and any("Checksum mismatch" in p for p in result["problems"])
    assert not backup_service.verify_backup(tmp_path / "nope.zip")["ok"]


def test_restore_refuses_a_non_empty_folder(tmp_db, tmp_path):
    _make_data(tmp_db)
    zip_path = backup_service.create_full_backup(tmp_db, dest_dir=tmp_path)
    (tmp_path / "live").mkdir()
    (tmp_path / "live" / "x.txt").write_text("existing data")
    with pytest.raises(RuntimeError):
        backup_service.restore_to_folder(zip_path, tmp_path / "live")
