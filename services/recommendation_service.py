"""
Recommendation service (Phase 4).

A transparent scoring model — no external libraries:
    score = 3 * same-subject affinity
          + 2 * rating of the explanation (0-5)
          + 1 * popularity (log-scaled views)
excluding items the user already completed, bookmarked, or authored.
"""

from database import get_connection


def recommendations_for_user(db_path, user_id, limit=5):
    """Personalized recommendations. Falls back to popular new content."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT e.id, e.title, e.description, e.subject_id, e.author_id,
                      s.name AS subject_name,
                      u.full_name AS author_name,
                      AVG(r.score) AS avg_rating, COUNT(r.id) AS rating_count, e.views
               FROM explanations e
               JOIN subjects s ON s.id = e.subject_id
               JOIN users u ON u.id = e.author_id
               LEFT JOIN ratings r ON r.explanation_id = e.id
               WHERE e.author_id != ?
                 AND e.id NOT IN (SELECT explanation_id FROM completions WHERE user_id = ?)
                 AND e.id NOT IN (SELECT explanation_id FROM bookmarks WHERE user_id = ?)
               GROUP BY e.id, s.name, u.full_name""",
            (user_id, user_id, user_id),
        ).fetchall()

        affinity = {}
        for row in conn.execute(
            """SELECT e.subject_id, COUNT(*) AS n
               FROM completions c
               JOIN explanations e ON e.id = c.explanation_id
               WHERE c.user_id = ?
               GROUP BY e.subject_id""",
            (user_id,),
        ).fetchall():
            affinity[row["subject_id"]] = row["n"]

        scored = []
        for row in rows:
            avg = row["avg_rating"] or 0.0
            import math

            score = (
                3.0 * affinity.get(row["subject_id"], 0)
                + 2.0 * float(avg)
                + 1.0 * math.log1p(row["views"])
            )
            scored.append((score, row))

        scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
        return [dict(row) for _, row in scored[:limit]]
    finally:
        conn.close()


def trending(db_path, limit=5):
    """Most-viewed explanations — the fallback for cold-start users."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT e.id, e.title, e.description, s.name AS subject_name,
                      u.full_name AS author_name,
                      AVG(r.score) AS avg_rating, COUNT(r.id) AS rating_count, e.views
               FROM explanations e
               JOIN subjects s ON s.id = e.subject_id
               JOIN users u ON u.id = e.author_id
               LEFT JOIN ratings r ON r.explanation_id = e.id
               GROUP BY e.id, s.name, u.full_name ORDER BY e.views DESC, e.created_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
