"""
Discussion service (Phase 3): threaded comments on explanations.

Any signed-in user may comment. Authors and admins may delete comments
on their own explanations / any comment respectively.
"""

from database import get_connection


def add_comment(db_path, explanation_id, author_id, body, parent_id=None):
    """Add a comment. Returns (comment_id, error_message)."""
    if not body or not body.strip():
        return None, "Comment cannot be empty."
    if len(body.strip()) > 2000:
        return None, "Comment must be 2000 characters or fewer."

    conn = get_connection(db_path)
    try:
        if not conn.execute(
            "SELECT id FROM explanations WHERE id = ?", (explanation_id,)
        ).fetchone():
            return None, "Explanation not found."
        if parent_id is not None:
            parent = conn.execute(
                "SELECT id, explanation_id FROM comments WHERE id = ?", (parent_id,)
            ).fetchone()
            if parent is None or parent["explanation_id"] != explanation_id:
                return None, "The comment you are replying to no longer exists."
        cursor = conn.execute(
            "INSERT INTO comments (explanation_id, author_id, parent_id, body) VALUES (?, ?, ?, ?)",
            (explanation_id, author_id, parent_id, body.strip()),
        )
        conn.commit()
        _notify(db_path, explanation_id, author_id, parent_id)
        return cursor.lastrowid, None
    finally:
        conn.close()


def _notify(db_path, explanation_id, author_id, parent_id):
    """Notify the explanation author and/or the parent comment author."""
    try:
        from services import notification_service

        notification_service.notify_explanation_author(
            db_path, explanation_id, author_id,
            "Someone commented on your explanation",
            category="comment",
        )
        if parent_id:
            conn = get_connection(db_path)
            try:
                parent = conn.execute(
                    "SELECT author_id FROM comments WHERE id = ?", (parent_id,)
                ).fetchone()
            finally:
                conn.close()
            if parent and parent["author_id"] != author_id:
                notification_service.notify(
                    db_path, parent["author_id"], "Someone replied to your comment", category="reply"
                )
    except Exception:
        pass  # notifications must never break commenting


def list_comments(db_path, explanation_id):
    """All comments for one explanation, oldest first, as nested trees."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT c.id, c.parent_id, c.body, c.created_at,
                      u.full_name AS author_name, u.username AS author_username,
                      u.role AS author_role
               FROM comments c
               JOIN users u ON u.id = c.author_id
               WHERE c.explanation_id = ?
               ORDER BY c.created_at ASC""",
            (explanation_id,),
        ).fetchall()
    finally:
        conn.close()

    comments = [dict(r) for r in rows]
    by_id = {c["id"]: {**c, "replies": []} for c in comments}
    roots = []
    for c in comments:
        node = by_id[c["id"]]
        if c["parent_id"] and c["parent_id"] in by_id:
            by_id[c["parent_id"]]["replies"].append(node)
        else:
            roots.append(node)
    return roots


def count_comments(db_path, explanation_id=None) -> int:
    conn = get_connection(db_path)
    try:
        if explanation_id is None:
            return conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]
        return conn.execute(
            "SELECT COUNT(*) FROM comments WHERE explanation_id = ?", (explanation_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def delete_comment(db_path, comment_id, actor):
    """Author of the comment, author of the explanation, or admin may delete."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            """SELECT c.author_id, e.author_id AS exp_author_id
               FROM comments c JOIN explanations e ON e.id = c.explanation_id
               WHERE c.id = ?""",
            (comment_id,),
        ).fetchone()
        if row is None:
            return False, "Comment not found."
        allowed = (
            actor["role"] == "admin"
            or row["author_id"] == actor["id"]
            or row["exp_author_id"] == actor["id"]
        )
        if not allowed:
            return False, "You can only delete your own comments."
        conn.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
        conn.commit()
        return True, None
    finally:
        conn.close()
