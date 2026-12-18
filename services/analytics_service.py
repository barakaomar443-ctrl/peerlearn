"""
Analytics service (Phase 5): learning statistics for dashboards.

All read-only aggregations over existing tables.
"""

from database import get_connection


def user_stats(db_path, user_id):
    """Personal learning statistics for one user."""
    conn = get_connection(db_path)
    try:
        completed = conn.execute(
            "SELECT COUNT(*) FROM completions WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        bookmarks = conn.execute(
            "SELECT COUNT(*) FROM bookmarks WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
        ratings_given = conn.execute(
            "SELECT COUNT(*) FROM ratings WHERE student_id = ?", (user_id,)
        ).fetchone()[0]
        comments_written = conn.execute(
            "SELECT COUNT(*) FROM comments WHERE author_id = ?", (user_id,)
        ).fetchone()[0]
        explanations_authored = conn.execute(
            "SELECT COUNT(*) FROM explanations WHERE author_id = ?", (user_id,)
        ).fetchone()[0]
        views_on_authored = conn.execute(
            "SELECT COALESCE(SUM(views), 0) FROM explanations WHERE author_id = ?",
            (user_id,),
        ).fetchone()[0]
        avg_rating_received = conn.execute(
            """SELECT AVG(r.score) FROM ratings r
               JOIN explanations e ON e.id = r.explanation_id
               WHERE e.author_id = ?""",
            (user_id,),
        ).fetchone()[0]
        return {
            "completed": completed,
            "bookmarks": bookmarks,
            "ratings_given": ratings_given,
            "comments_written": comments_written,
            "explanations_authored": explanations_authored,
            "views_on_authored": views_on_authored,
            "avg_rating_received": (
                round(float(avg_rating_received), 2)
                if avg_rating_received is not None else None
            ),
        }
    finally:
        conn.close()


def platform_stats(db_path):
    """Platform-wide totals for the admin dashboard."""
    conn = get_connection(db_path)
    try:
        def one(sql):
            return conn.execute(sql).fetchone()[0]

        return {
            "users": one("SELECT COUNT(*) FROM users"),
            "students": one("SELECT COUNT(*) FROM users WHERE role = 'student'"),
            "explainers": one(
                "SELECT COUNT(*) FROM users WHERE role IN ('explainer', 'advisor')"
            ),
            "subjects": one("SELECT COUNT(*) FROM subjects"),
            "explanations": one("SELECT COUNT(*) FROM explanations"),
            "ratings": one("SELECT COUNT(*) FROM ratings"),
            "comments": one("SELECT COUNT(*) FROM comments"),
            "views": one("SELECT COALESCE(SUM(views), 0) FROM explanations"),
            "avg_rating": (
                round(float(one("SELECT AVG(score) FROM ratings")), 2)
                if one("SELECT COUNT(*) FROM ratings") else None
            ),
        }
    finally:
        conn.close()


def top_subjects(db_path, limit=5):
    """Subjects ranked by number of explanations."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT s.name, COUNT(e.id) AS explanation_count,
                      COALESCE(SUM(e.views), 0) AS total_views
               FROM subjects s
               LEFT JOIN explanations e ON e.subject_id = s.id
               GROUP BY s.id ORDER BY explanation_count DESC, s.name LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def top_authors(db_path, limit=5):
    """Authors ranked by average rating received (min 1 rating)."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT u.full_name, u.username,
                      COUNT(DISTINCT e.id) AS explanation_count,
                      ROUND(AVG(r.score), 2) AS avg_rating,
                      COUNT(r.id) AS rating_count
               FROM users u
               JOIN explanations e ON e.author_id = u.id
               LEFT JOIN ratings r ON r.explanation_id = e.id
               GROUP BY u.id
               HAVING COUNT(r.id) > 0
               ORDER BY avg_rating DESC, rating_count DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def activity_last_days(db_path, days=14):
    """Counts of explanations, ratings, and comments per day for recent days (oldest first, UTC days).

    The day list is built in Python and the counts come from three grouped queries, so the same code runs on
    SQLite and PostgreSQL (the old query relied on SQLite-only date arithmetic).
    """
    from datetime import datetime, timedelta, timezone
    days = max(1, min(int(days), 14))
    today = datetime.now(timezone.utc).date()
    dates = [(today - timedelta(days=days - 1 - i)).isoformat() for i in range(days)]
    conn = get_connection(db_path)
    try:
        counts = {}
        for key, table in (("explanations", "explanations"), ("ratings", "ratings"), ("comments", "comments")):
            rows = conn.execute(
                f"SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS n FROM {table} "
                "WHERE substr(created_at, 1, 10) >= ? GROUP BY substr(created_at, 1, 10)",
                (dates[0],),
            ).fetchall()
            counts[key] = {r["day"]: r["n"] for r in rows}
        return [{"date": d, "explanations": counts["explanations"].get(d, 0),
                 "ratings": counts["ratings"].get(d, 0), "comments": counts["comments"].get(d, 0)} for d in dates]
    finally:
        conn.close()
