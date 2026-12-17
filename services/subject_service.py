"""
Subject service: admin-managed subject catalog.

Only admins may create, edit, or delete subjects. Everyone logged in
can browse them. These rules are enforced here, in the service layer.
"""

from database import get_connection
from models import Subject
from utils.validators import validate_subject_name


def _row_to_subject(row) -> Subject:
    return Subject(
        id=row["id"],
        name=row["name"],
        description=row["description"],
        category=row["category"],
        created_at=row["created_at"],
    )


def create_subject(db_path, name, description, category, actor_role):
    """Create a subject. Only admins may call this."""
    if actor_role != "admin":
        return None, "Only administrators can create subjects."
    if error := validate_subject_name(name):
        return None, error

    conn = get_connection(db_path)
    try:
        existing = conn.execute(
            "SELECT id FROM subjects WHERE name = ?", (name.strip(),)
        ).fetchone()
        if existing:
            return None, "A subject with that name already exists."

        cursor = conn.execute(
            "INSERT INTO subjects (name, description, category) VALUES (?, ?, ?)",
            (name.strip(), description.strip(), category.strip() or "General"),
        )
        conn.commit()
        return get_subject(db_path, cursor.lastrowid), None
    finally:
        conn.close()


def update_subject(db_path, subject_id, name, description, category, actor_role):
    if actor_role != "admin":
        return None, "Only administrators can edit subjects."
    if error := validate_subject_name(name):
        return None, error

    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT id FROM subjects WHERE id = ?", (subject_id,)).fetchone():
            return None, "Subject not found."
        existing = conn.execute(
            "SELECT id FROM subjects WHERE name = ? AND id != ?",
            (name.strip(), subject_id),
        ).fetchone()
        if existing:
            return None, "A subject with that name already exists."
        conn.execute(
            "UPDATE subjects SET name = ?, description = ?, category = ? WHERE id = ?",
            (name.strip(), description.strip(), category.strip() or "General", subject_id),
        )
        conn.commit()
        return get_subject(db_path, subject_id), None
    finally:
        conn.close()


def delete_subject(db_path, subject_id, actor_role):
    """Delete a subject and (via cascade) its explanations and ratings."""
    if actor_role != "admin":
        return False, "Only administrators can delete subjects."

    conn = get_connection(db_path)
    try:
        cursor = conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
        conn.commit()
        if cursor.rowcount == 0:
            return False, "Subject not found."
        return True, None
    finally:
        conn.close()


def get_subject(db_path, subject_id):
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
        return _row_to_subject(row) if row else None
    finally:
        conn.close()


def list_subjects(db_path):
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM subjects ORDER BY name").fetchall()
        return [_row_to_subject(r) for r in rows]
    finally:
        conn.close()


def count_subjects(db_path) -> int:
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
    finally:
        conn.close()


def list_categories(db_path):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT DISTINCT category FROM subjects ORDER BY category"
        ).fetchall()
        return [r["category"] for r in rows]
    finally:
        conn.close()
