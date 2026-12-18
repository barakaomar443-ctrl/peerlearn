"""
Explanation service: creating, editing, deleting, listing, and viewing.

Permission model:
    - Explainers (and admins) create explanations.
    - Authors may edit or delete only their OWN explanations.
    - Admins may delete any explanation.
    - Any logged-in user may read and search.
These rules are enforced here, not in the UI.
"""

from database import get_connection
from models import Explanation

BASE_QUERY = """
SELECT e.id, e.subject_id, e.author_id, u.full_name AS author_name,
       s.name AS subject_name, e.title, e.description, e.content,
       e.views, e.created_at, e.updated_at,
       AVG(r.score) AS avg_rating,
       COUNT(r.id) AS rating_count
FROM explanations e
JOIN users u    ON u.id = e.author_id
JOIN subjects s ON s.id = e.subject_id
LEFT JOIN ratings r ON r.explanation_id = e.id
"""


def _row_to_explanation(row) -> Explanation:
    avg = row["avg_rating"]
    return Explanation(
        id=row["id"],
        subject_id=row["subject_id"],
        author_id=row["author_id"],
        author_name=row["author_name"],
        subject_name=row["subject_name"],
        title=row["title"],
        description=row["description"],
        content=row["content"],
        views=row["views"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        avg_rating=float(avg) if avg is not None else None,
        rating_count=row["rating_count"],
    )


def create_explanation(db_path, subject_id, author_id, title, description, content, actor_role):
    if actor_role not in ("explainer", "admin", "advisor"):
        return None, "Only explainers can publish explanations."
    if not subject_id:
        return None, "Please choose a subject."
    if not title or not title.strip():
        return None, "Title is required."
    if not content or not content.strip():
        return None, "Explanation content is required."

    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT id FROM subjects WHERE id = ?", (subject_id,)).fetchone():
            return None, "That subject does not exist."
        cursor = conn.execute(
            """INSERT INTO explanations (subject_id, author_id, title, description, content)
               VALUES (?, ?, ?, ?, ?)""",
            (subject_id, author_id, title.strip(), description.strip(), content),
        )
        conn.commit()
        return get_explanation(db_path, cursor.lastrowid), None
    finally:
        conn.close()


def update_explanation(db_path, explanation_id, title, description, content, actor):
    """Update an explanation. Only its author (or an admin) may do this."""
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM explanations WHERE id = ?", (explanation_id,)).fetchone()
        if row is None:
            return None, "Explanation not found."
        if actor["role"] != "admin" and row["author_id"] != actor["id"]:
            return None, "You can only edit your own explanations."
        if not title or not title.strip():
            return None, "Title is required."
        if not content or not content.strip():
            return None, "Explanation content is required."

        conn.execute(
            """UPDATE explanations
               SET title = ?, description = ?, content = ?, updated_at = datetime('now')
               WHERE id = ?""",
            (title.strip(), description.strip(), content, explanation_id),
        )
        conn.commit()
        return get_explanation(db_path, explanation_id), None
    finally:
        conn.close()


def delete_explanation(db_path, explanation_id, actor):
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT author_id FROM explanations WHERE id = ?", (explanation_id,)).fetchone()
        if row is None:
            return False, "Explanation not found."
        if actor["role"] != "admin" and row["author_id"] != actor["id"]:
            return False, "You can only delete your own explanations."
        conn.execute("DELETE FROM explanations WHERE id = ?", (explanation_id,))
        conn.commit()
        return True, None
    finally:
        conn.close()


def get_explanation(db_path, explanation_id):
    conn = get_connection(db_path)
    try:
        row = conn.execute(BASE_QUERY + "WHERE e.id = ? GROUP BY e.id, u.full_name, s.name", (explanation_id,)).fetchone()
        # LEFT JOIN with aggregates can return one all-NULL row after a delete.
        if row is None or row["id"] is None:
            return None
        return _row_to_explanation(row)
    finally:
        conn.close()


def increment_views_once(db_path, explanation_id, already_viewed: bool):
    """Increase the view counter only when this session has not already done so."""
    if already_viewed:
        return
    conn = get_connection(db_path)
    try:
        conn.execute(
            "UPDATE explanations SET views = views + 1 WHERE id = ?", (explanation_id,)
        )
        conn.commit()
    finally:
        conn.close()


def list_explanations(db_path, search="", subject_id=None, category=None,
                      author_id=None, limit=None):
    """Search and filter explanations.

    search     — matches title or content keywords (case-insensitive)
    subject_id — restrict to one subject
    category   — restrict to subjects in one category
    author_id  — restrict to one author (for 'my explanations' views)
    """
    clauses, params = [], []
    if search and search.strip():
        # Escape LIKE wildcards so user input is matched literally.
        term = (search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_"))
        term = f"%{term}%"
        clauses.append("(e.title LIKE ? ESCAPE '\\' OR e.description LIKE ? ESCAPE '\\' "
                       "OR e.content LIKE ? ESCAPE '\\')")
        params += [term, term, term]
    if subject_id is not None:
        clauses.append("e.subject_id = ?")
        params.append(subject_id)
    if category is not None:
        clauses.append("s.category = ?")
        params.append(category)
    if author_id is not None:
        clauses.append("e.author_id = ?")
        params.append(author_id)

    sql = BASE_QUERY
    if clauses:
        sql += "WHERE " + " AND ".join(clauses) + " "
    sql += "GROUP BY e.id, u.full_name, s.name ORDER BY e.created_at DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(limit)

    conn = get_connection(db_path)
    try:
        rows = conn.execute(sql, params).fetchall()
        return [_row_to_explanation(r) for r in rows]
    finally:
        conn.close()


def count_explanations(db_path) -> int:
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM explanations").fetchone()[0]
    finally:
        conn.close()


def total_views(db_path) -> int:
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT COALESCE(SUM(views), 0) FROM explanations").fetchone()
        return row[0]
    finally:
        conn.close()
