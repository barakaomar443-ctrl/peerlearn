#!/usr/bin/env python3
"""Full backup of the SQLite database + uploads (read-only on live data), and verification.

    python scripts/backup_full.py create [folder]      # default folder: ./backups
    python scripts/backup_full.py verify <backup.zip>
    python scripts/backup_full.py restore <backup.zip> <new_empty_folder>
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from services import backup_service  # noqa: E402


def main(argv):
    if len(argv) >= 1 and argv[0] == "create":
        path = backup_service.create_full_backup(dest_dir=argv[1] if len(argv) > 1 else ROOT / "backups")
        result = backup_service.verify_backup(path)
        print(f"Backup written: {path}")
        print(f"Verified: {'OK' if result['ok'] else 'FAILED ' + str(result['problems'])}")
        print("Rows per table:", {k: v for k, v in result["table_counts"].items() if v})
        print(f"Uploaded files included: {result['files']}")
        return 0 if result["ok"] else 1
    if len(argv) == 2 and argv[0] == "verify":
        result = backup_service.verify_backup(argv[1])
        print("OK" if result["ok"] else "FAILED: " + "; ".join(result["problems"]))
        print("Rows per table:", {k: v for k, v in result["table_counts"].items() if v}, "| files:", result["files"])
        return 0 if result["ok"] else 1
    if len(argv) == 3 and argv[0] == "restore":
        print("Restored into", backup_service.restore_to_folder(argv[1], argv[2]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
