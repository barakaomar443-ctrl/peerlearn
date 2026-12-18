"""
Bookmark and completion tracking (Phase 2).

Any signed-in user can bookmark or mark explanations as completed.
Enforcement lives here: duplicate saves are updates, never new rows.
"""

from database import get_connection


def toggle_bookmark(db_path, user_id, explanation_id):
    """Add a bookmark if missing, remove it if present. Returns (saved, error)."""
    conn = get_connection(db_path)
    try:
        if not conn.execute(
            "SELECT id FROM explanations WHERE id = ?", (explanation_id,)
        ).fetchone():
            return False, "Explanation not found."
        existing = conn.execute(
            "SELECT id FROM bookmarks WHERE user_id = ? AND explanation_id = ?",
            (user_id, explanation_id),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM bookmarks WHERE id = ?", (existing["id"],))
            conn.commit()
            return False, None  # now removed
        conn.execute(
            "INSERT INTO bookmarks (user_id, explanation_id) VALUES (?, ?)",
            (user_id, explanation_id),
        )
        conn.commit()
        return True, None  # now saved
    finally:
        conn.close()


def is_bookmarked(db_path, user_id, explanation_id) -> bool:
    conn = get_connection(db_path)
    try:
        return conn.execute(
            "SELECT 1 FROM bookmarks WHERE user_id = ? AND explanation_id = ?",
            (user_id, explanation_id),
        ).fetchone() is not None
    finally:
        conn.close()


def list_bookmarks(db_path, user_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT e.id, e.title, e.description, s.name AS subject_name,
                      u.full_name AS author_name,
                      AVG(r.score) AS avg_rating, COUNT(r.id) AS rating_count,
                      b.created_at AS saved_at
               FROM bookmarks b
               JOIN explanations e ON e.id = b.explanation_id
               JOIN subjects s ON s.id = e.subject_id
               JOIN users u ON u.id = e.author_id
               LEFT JOIN ratings r ON r.explanation_id = e.id
               WHERE b.user_id = ?
               GROUP BY e.id, s.name, u.full_name, b.created_at ORDER BY b.created_at DESC""",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def toggle_completion(db_path, user_id, explanation_id):
    """Mark an explanation completed, or unmark it. Returns (completed, error)."""
    conn = get_connection(db_path)
    try:
        if not conn.execute(
            "SELECT id FROM explanations WHERE id = ?", (explanation_id,)
        ).fetchone():
            return False, "Explanation not found."
        existing = conn.execute(
            "SELECT id FROM completions WHERE user_id = ? AND explanation_id = ?",
            (user_id, explanation_id),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM completions WHERE id = ?", (existing["id"],))
            conn.commit()
            return False, None
        conn.execute(
            "INSERT INTO completions (user_id, explanation_id) VALUES (?, ?)",
            (user_id, explanation_id),
        )
        conn.commit()
        return True, None
    finally:
        conn.close()


def is_completed(db_path, user_id, explanation_id) -> bool:
    conn = get_connection(db_path)
    try:
        return conn.execute(
            "SELECT 1 FROM completions WHERE user_id = ? AND explanation_id = ?",
            (user_id, explanation_id),
        ).fetchone() is not None
    finally:
        conn.close()


def count_completions(db_path, user_id) -> int:
    conn = get_connection(db_path)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM completions WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def list_completed_ids(db_path, user_id) -> set:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT explanation_id FROM completions WHERE user_id = ?", (user_id,)
        ).fetchall()
        return {r["explanation_id"] for r in rows}
    finally:
        conn.close()


def list_related(db_path, explanation_id, limit=3):
    """Other explanations in the same subject, best-rated first."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT e.id, e.title, e.description, s.name AS subject_name,
                      u.full_name AS author_name,
                      AVG(r.score) AS avg_rating, COUNT(r.id) AS rating_count
               FROM explanations e
               JOIN subjects s ON s.id = e.subject_id
               JOIN users u ON u.id = e.author_id
               LEFT JOIN ratings r ON r.explanation_id = e.id
               WHERE e.subject_id = (SELECT subject_id FROM explanations WHERE id = ?)
                 AND e.id != ?
               GROUP BY e.id, s.name, u.full_name
               ORDER BY AVG(r.score) DESC NULLS LAST, e.views DESC
               LIMIT ?""",
            (explanation_id, explanation_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
