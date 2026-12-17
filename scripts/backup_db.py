#!/usr/bin/env python3
"""Create and restore validated, consistent SQLite backups for PeerLearn."""

import os
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from database import DB_PATH  # noqa: E402

BACKUP_DIR = ROOT / "backups"


def _valid_peerlearn_database(path: Path) -> bool:
    try:
        conn = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True, timeout=10)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return False
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            return {"users", "subjects", "explanations"}.issubset(tables)
        finally:
            conn.close()
    except (sqlite3.Error, OSError):
        return False


def backup(target: Path | None = None) -> Path:
    if not DB_PATH.exists() or not _valid_peerlearn_database(DB_PATH):
        raise RuntimeError(f"Active database is missing or invalid: {DB_PATH}")
    if target is None:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        target = BACKUP_DIR / f"peerlearn_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    target = target.expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(DB_PATH), timeout=30)
    destination = sqlite3.connect(str(target), timeout=30)
    try:
        source.backup(destination)
        destination.execute("PRAGMA integrity_check")
    finally:
        destination.close()
        source.close()
    if not _valid_peerlearn_database(target):
        target.unlink(missing_ok=True)
        raise RuntimeError("Backup verification failed; invalid backup removed.")
    print(f"Backup created: {target}")
    return target


def restore(backup_file: Path, confirmation: str | None = None) -> bool:
    source = backup_file.expanduser().resolve()
    target = DB_PATH.expanduser().resolve()
    if not source.is_file() or source == target or not _valid_peerlearn_database(source):
        raise ValueError("Restore source is missing, identical to the active database, or not a valid PeerLearn database.")
    answer = confirmation if confirmation is not None else input(
        f"This replaces {target}. A safety backup will be made first. Type YES to continue: "
    )
    if answer.strip() != "YES":
        print("Restore cancelled.")
        return False

    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        backup(target=target.parent / f"{target.stem}_pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}{target.suffix}")

    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".restore", dir=target.parent)
    os.close(fd)
    temporary = Path(temp_name)
    try:
        source_conn = sqlite3.connect(str(source))
        target_conn = sqlite3.connect(str(temporary))
        try:
            source_conn.backup(target_conn)
        finally:
            source_conn.close()
            target_conn.close()
        if not _valid_peerlearn_database(temporary):
            raise RuntimeError("Restored database failed integrity verification.")
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Database restored from {source} to {target}")
    return True


if __name__ == "__main__":
    try:
        if len(sys.argv) >= 3 and sys.argv[1] == "restore":
            restore(Path(sys.argv[2]))
        elif len(sys.argv) == 1:
            backup()
        else:
            print("Usage: python scripts/backup_db.py [restore BACKUP_FILE]", file=sys.stderr)
            sys.exit(2)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
