"""
Rating service: 1-5 star ratings on explanations.

Rules enforced here:
    - One rating per student per explanation (created once, then updated).
    - Authors can never rate their own explanations.
    - Scores must be integers 1..5.
"""

from database import get_connection
from services import events
from utils.validators import validate_rating


def rate_explanation(db_path, explanation_id, student_id, score, actor_role):
    """Create or update a rating. Returns (rating_id, error_message)."""
    if error := validate_rating(score):
        return None, error

    conn = get_connection(db_path)
    try:
        exp = conn.execute(
            "SELECT author_id FROM explanations WHERE id = ?", (explanation_id,)
        ).fetchone()
        if exp is None:
            return None, "Explanation not found."
        if exp["author_id"] == student_id:
            return None, "You cannot rate your own explanation."
        if actor_role != "student":
            return None, "Only students can rate explanations."

        existing = conn.execute(
            "SELECT id FROM ratings WHERE explanation_id = ? AND student_id = ?",
            (explanation_id, student_id),
        ).fetchone()

        if existing:
            conn.execute(
                """UPDATE ratings SET score = ?, updated_at = datetime('now')
                   WHERE explanation_id = ? AND student_id = ?""",
                (score, explanation_id, student_id),
            )
            conn.commit()
            events.publish("rated", db_path=db_path, explanation_id=explanation_id, student_id=student_id, score=score, updated=True)
            return existing["id"], None

        conn.execute(
            """INSERT INTO ratings (explanation_id, student_id, score)
               VALUES (?, ?, ?)""",
            (explanation_id, student_id, score),
        )
        conn.commit()
        events.publish("rated", db_path=db_path, explanation_id=explanation_id, student_id=student_id, score=score, updated=False)
        return get_user_rating(db_path, explanation_id, student_id), None
    finally:
        conn.close()


def _notify_rating(db_path, explanation_id, student_id, score, updated):
    """Subscriber: notify the explanation author."""
    from services import notification_service

    verb = "updated" if updated else "rated"
    notification_service.notify_explanation_author(
        db_path, explanation_id, student_id,
        f"Someone {verb} your explanation {score}/5",
        category="rating",
    )


events.subscribe("rated", _notify_rating)


def get_user_rating(db_path, explanation_id, student_id):
    """Return the student's current score for an explanation, or None."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT score FROM ratings WHERE explanation_id = ? AND student_id = ?",
            (explanation_id, student_id),
        ).fetchone()
        return row["score"] if row else None
    finally:
        conn.close()


def get_rating_summary(db_path, explanation_id):
    """Return (average, count) for one explanation."""
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT AVG(score) AS avg_score, COUNT(*) AS n FROM ratings WHERE explanation_id = ?",
            (explanation_id,),
        ).fetchone()
        avg = float(row["avg_score"]) if row["avg_score"] is not None else None
        return avg, row["n"]
    finally:
        conn.close()


def count_ratings(db_path) -> int:
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM ratings").fetchone()[0]
    finally:
        conn.close()
