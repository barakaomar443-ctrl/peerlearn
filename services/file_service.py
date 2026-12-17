"""
File storage for study-group chat attachments.

Files live on disk (next to the database, in an `uploads/` folder) under random
names, so a user-supplied file name can never point outside that folder. The
original name is kept in the database for display and download only.

Any file type is accepted except a short list of Windows executables / installers
(`BLOCKED_EXTENSIONS`, edit it if you really need them). Limits can be changed with
`GROUP_MAX_FILE_MB` and `GROUP_MAX_FILES` in `.env`.
"""

import mimetypes
import os
import re
import shutil
import uuid
from pathlib import Path

import database

BLOCKED_EXTENSIONS = {
    ".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".pif", ".vbs", ".vbe",
    ".jar", ".dll", ".apk", ".app", ".ps1", ".reg", ".lnk",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".m4v", ".ogv"}


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def max_file_bytes() -> int:
    return _int_env("GROUP_MAX_FILE_MB", 25) * 1024 * 1024


def max_files_per_message() -> int:
    return _int_env("GROUP_MAX_FILES", 5)


def uploads_root(db_path=None) -> Path:
    """Folder that holds every uploaded file (created on demand)."""
    base = Path(db_path) if db_path else Path(database.DB_PATH)
    root = base.parent / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root


def safe_name(name: str) -> str:
    """Display-safe file name: no folders, no control characters, bounded length."""
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip().strip(".")
    if len(name) > 120:
        stem, dot, ext = name.rpartition(".")
        name = (stem[: 115 - len(ext)] + dot + ext) if dot and len(ext) <= 10 else name[:120]
    return name or "file"


def extension(name: str) -> str:
    return Path(name).suffix.lower()


def guess_mime(name: str) -> str:
    return mimetypes.guess_type(name)[0] or "application/octet-stream"


def kind_of(name: str) -> str:
    """'image' | 'audio' | 'video' | 'file' — decides how the chat shows it."""
    ext = extension(name)
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    if ext in VIDEO_EXTENSIONS:
        return "video"
    return "file"


def validate_upload(name: str, size: int) -> str | None:
    """Return an error message, or None if the file may be uploaded."""
    if size <= 0:
        return f"'{safe_name(name)}' is empty."
    if size > max_file_bytes():
        return f"'{safe_name(name)}' is larger than {max_file_bytes() // (1024 * 1024)} MB."
    if extension(name) in BLOCKED_EXTENSIONS:
        return f"'{safe_name(name)}': this file type is not allowed."
    return None


def group_dir(db_path, group_id: int) -> Path:
    path = uploads_root(db_path) / "groups" / str(int(group_id))
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_group_file(db_path, group_id: int, name: str, data: bytes) -> str:
    """Write bytes under a random name and return that stored name."""
    stored = uuid.uuid4().hex
    (group_dir(db_path, group_id) / stored).write_bytes(data)
    return stored


def read_group_file(db_path, group_id: int, stored: str) -> bytes | None:
    if not re.fullmatch(r"[0-9a-f]{32}", stored or ""):
        return None
    path = group_dir(db_path, group_id) / stored
    return path.read_bytes() if path.is_file() else None


def delete_group_file(db_path, group_id: int, stored: str) -> None:
    if re.fullmatch(r"[0-9a-f]{32}", stored or ""):
        try:
            (group_dir(db_path, group_id) / stored).unlink(missing_ok=True)
        except OSError:
            pass


def delete_group_files(db_path, group_id: int) -> None:
    """Remove every file of a group (used when the group is deleted)."""
    shutil.rmtree(uploads_root(db_path) / "groups" / str(int(group_id)), ignore_errors=True)


def human_size(num: int) -> str:
    size = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{num} B"
