#!/usr/bin/env python3
"""Wipe ALL PeerLearn data so the platform starts as if nobody ever registered.

Deletes the SQLite database (and its -wal/-shm files) and every uploaded file (the `uploads/` folder next to it).
The tables are recreated empty on the next app start, and the first admin is created again from the
PEERLEARN_ADMIN_* settings. A backup is made first unless you pass --no-backup.

    python scripts/reset_data.py            # asks you to type RESET to confirm
    python scripts/reset_data.py --yes      # no question (for scripts)
"""
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from database import DB_PATH  # noqa: E402


def main(argv):
    yes, backup = "--yes" in argv, "--no-backup" not in argv
    uploads = DB_PATH.parent / "uploads"
    targets = [p for p in (DB_PATH, Path(f"{DB_PATH}-wal"), Path(f"{DB_PATH}-shm")) if p.exists()]
    if not targets and not uploads.exists():
        print(f"Nothing to delete: no database at {DB_PATH}.")
        return 0
    print(f"This will DELETE the database {DB_PATH} and the folder {uploads}.")
    if not yes and input("Type RESET to continue: ").strip() != "RESET":
        print("Cancelled.")
        return 1
    if backup and DB_PATH.exists():
        dest = ROOT / "backups" / f"before_reset_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DB_PATH, dest)
        print(f"Backup saved to {dest}")
    for p in targets:
        p.unlink()
    shutil.rmtree(uploads, ignore_errors=True)
    print("Done. Start the app again: empty tables are created and the admin is rebuilt from PEERLEARN_ADMIN_*.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
