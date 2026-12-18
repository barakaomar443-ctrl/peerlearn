"""Full, verifiable backup of a SQLite-based PeerLearn installation (database + every uploaded file).

Why this exists: the admin "Export" buttons only give a partial view (no password hashes, no group chats, no GPA data,
no files). A complete backup needs the database file itself plus the uploads folder. This module READS the live
data only: the database is copied with SQLite's online backup API (consistent even while the app is running, WAL
included) and nothing in the live database or uploads folder is modified.

The result is one ZIP:
    peerlearn.db        consistent copy of the database
    uploads/...         every uploaded file, same relative paths
    MANIFEST.json       creation time, row count of every table, size + SHA-256 of every file

verify_backup() re-opens a ZIP and checks all of that, so a backup is proven good before anything is changed.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import database

MANIFEST = "MANIFEST.json"
DB_NAME = "peerlearn.db"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _table_counts(db_file: Path) -> dict:
    conn = sqlite3.connect(f"file:{db_file.resolve().as_posix()}?mode=ro", uri=True)
    try:
        names = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        return {n: conn.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    finally:
        conn.close()


def create_full_backup(db_path=None, dest_dir=None) -> Path:
    """Create the backup ZIP and return its path. Raises RuntimeError if the database is not SQLite."""
    # getattr: this module must also work on the older database.py that has no PostgreSQL support (backup-only patch)
    if getattr(database, "using_postgres", lambda _p=None: False)(db_path):
        raise RuntimeError("Full file backups are for the SQLite database. For PostgreSQL use the Supabase "
                           "backups or pg_dump (see DATA_PRESERVATION.md).")
    source = Path(db_path) if db_path else database.DB_PATH
    if not source.exists():
        raise RuntimeError(f"Database file not found: {source}")
    # Path only: file_service.uploads_root() would CREATE the folder, and a backup must not change the live data folder.
    uploads = source.parent / "uploads"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(dest_dir) if dest_dir else Path(tempfile.mkdtemp(prefix="peerlearn_backup_"))
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"peerlearn_full_backup_{stamp}.zip"

    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / DB_NAME
        src = sqlite3.connect(f"file:{source.resolve().as_posix()}?mode=ro", uri=True, timeout=30)
        dst = sqlite3.connect(str(snapshot))
        try:
            src.backup(dst)                      # online backup API: consistent, read-only on the source
        finally:
            dst.close()
            src.close()
        check = sqlite3.connect(str(snapshot))
        try:
            if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError("Database integrity check failed on the snapshot; backup aborted.")
        finally:
            check.close()

        files = []
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot, DB_NAME)
            if uploads.exists():
                for path in sorted(p for p in uploads.rglob("*") if p.is_file()):
                    rel = "uploads/" + path.relative_to(uploads).as_posix()
                    zf.write(path, rel)
                    files.append({"path": rel, "size": path.stat().st_size, "sha256": _sha256(path)})
            manifest = {
                "app": "PeerLearn", "format": 1,
                "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                "database": {"file": DB_NAME, "size": snapshot.stat().st_size, "sha256": _sha256(snapshot),
                             "table_counts": _table_counts(snapshot)},
                "files": files,
            }
            zf.writestr(MANIFEST, json.dumps(manifest, indent=2))
    return target


def verify_backup(zip_path) -> dict:
    """Check a backup ZIP. Returns {"ok": bool, "problems": [...], "table_counts": {...}, "files": n}."""
    problems, counts, n_files = [], {}, 0
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as exc:
        return {"ok": False, "problems": [f"Not a valid ZIP: {exc}"], "table_counts": {}, "files": 0}
    with zf, tempfile.TemporaryDirectory() as tmp:
        bad = zf.testzip()
        if bad:
            problems.append(f"Corrupt entry in ZIP: {bad}")
        try:
            manifest = json.loads(zf.read(MANIFEST))
        except (KeyError, ValueError):
            return {"ok": False, "problems": problems + ["MANIFEST.json missing or unreadable"],
                    "table_counts": {}, "files": 0}
        zf.extract(DB_NAME, tmp)
        db_file = Path(tmp) / DB_NAME
        if _sha256(db_file) != manifest["database"]["sha256"]:
            problems.append("Database checksum does not match the manifest")
        conn = sqlite3.connect(str(db_file))
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                problems.append("SQLite integrity_check failed")
        finally:
            conn.close()
        counts = _table_counts(db_file)
        if counts != manifest["database"]["table_counts"]:
            problems.append("Table row counts differ from the manifest")
        names = set(zf.namelist())
        for entry in manifest["files"]:
            n_files += 1
            if entry["path"] not in names:
                problems.append(f"Missing file: {entry['path']}")
                continue
            digest = hashlib.sha256()
            with zf.open(entry["path"]) as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != entry["sha256"]:
                problems.append(f"Checksum mismatch: {entry['path']}")
    return {"ok": not problems, "problems": problems, "table_counts": counts, "files": n_files}


def restore_to_folder(zip_path, target_dir) -> Path:
    """Unpack a verified backup into an EMPTY folder (never over live data). Returns the folder."""
    target = Path(target_dir)
    if target.exists() and any(target.iterdir()):
        raise RuntimeError(f"{target} is not empty; restore into a new, empty folder.")
    result = verify_backup(zip_path)
    if not result["ok"]:
        raise RuntimeError("Backup failed verification: " + "; ".join(result["problems"]))
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(target)
    return target
