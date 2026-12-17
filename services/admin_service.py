"""
Advanced admin service (Phase 8): user management and data export.

Admin-only operations, enforced here in the service layer. Admins can
change roles but can never delete or demote themselves (locks out).
"""

import csv
import io
import json

from database import get_connection

VALID_ROLES = ("student", "explainer", "advisor", "admin")


def _require_admin(actor):
    if actor is None or actor.get("role") != "admin":
        return "Only administrators can perform this action."
    return None


def list_users(db_path, search=""):
    """All users with contribution counts, optionally filtered by search."""
    conn = get_connection(db_path)
    try:
        sql = """SELECT u.id, u.username, u.email, u.full_name, u.role, u.created_at,
                        (SELECT COUNT(*) FROM explanations e WHERE e.author_id = u.id) AS explanations,
                        (SELECT COUNT(*) FROM comments c WHERE c.author_id = u.id) AS comments,
                        (SELECT COUNT(*) FROM ratings r WHERE r.student_id = u.id) AS ratings
                 FROM users u"""
        params = []
        if search and search.strip():
            sql += " WHERE u.username LIKE ? OR u.email LIKE ? OR u.full_name LIKE ?"
            term = f"%{search.strip()}%"
            params = [term, term, term]
        sql += " ORDER BY u.created_at DESC"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def change_user_role(db_path, actor, target_user_id, new_role):
    """Change a user's role. Admins cannot change their own role."""
    if error := _require_admin(actor):
        return error
    if new_role not in VALID_ROLES:
        return "Invalid role."
    if target_user_id == actor["id"]:
        return "You cannot change your own role."

    conn = get_connection(db_path)
    try:
        cursor = conn.execute("UPDATE users SET role = ? WHERE id = ?",
                              (new_role, target_user_id))
        conn.commit()
        if cursor.rowcount == 0:
            return "User not found."
        return None
    finally:
        conn.close()


def delete_user(db_path, actor, target_user_id):
    """Delete a user and all their content. Admins cannot delete themselves."""
    if error := _require_admin(actor):
        return False, error
    if target_user_id == actor["id"]:
        return False, "You cannot delete your own account."

    conn = get_connection(db_path)
    try:
        cursor = conn.execute("DELETE FROM users WHERE id = ?", (target_user_id,))
        conn.commit()
        if cursor.rowcount == 0:
            return False, "User not found."
        return True, None
    finally:
        conn.close()


def export_users_csv(db_path):
    """All user records as a CSV string (admin data export)."""
    users = list_users(db_path)
    if not users:
        return None
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(users[0].keys()))
    writer.writeheader()
    writer.writerows(users)
    return buffer.getvalue()


def export_platform_json(db_path):
    """Platform snapshot (users, subjects, explanations, ratings) as JSON."""
    conn = get_connection(db_path)
    try:
        data = {
            "users": [dict(r) for r in conn.execute(
                "SELECT id, username, email, full_name, role, created_at FROM users"
            ).fetchall()],
            "subjects": [dict(r) for r in conn.execute(
                "SELECT id, name, description, category FROM subjects"
            ).fetchall()],
            "explanations": [dict(r) for r in conn.execute(
                "SELECT id, subject_id, author_id, title, description, views, created_at "
                "FROM explanations"
            ).fetchall()],
            "ratings": [dict(r) for r in conn.execute(
                "SELECT id, explanation_id, student_id, score, created_at FROM ratings"
            ).fetchall()],
            "comments": [dict(r) for r in conn.execute(
                "SELECT id, explanation_id, author_id, parent_id, created_at FROM comments"
            ).fetchall()],
        }
        return json.dumps(data, indent=2, default=str)
    finally:
        conn.close()
