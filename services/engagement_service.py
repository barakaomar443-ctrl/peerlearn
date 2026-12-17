"""
Engagement service (Phases 2+5): reactions, reports, tags, achievements,
and the learning-activity log.
"""

from database import get_connection


# ---- Reactions (like / helpful) -------------------------------------------
def toggle_reaction(db_path, explanation_id, user_id, reaction):
    """Add or remove a 'like' or 'helpful' reaction. Returns (active, error)."""
    if reaction not in ("like", "helpful"):
        return False, "Invalid reaction type."
    conn = get_connection(db_path)
    try:
        existing = conn.execute(
            "SELECT id FROM reactions WHERE explanation_id = ? AND user_id = ? "
            "AND reaction = ?",
            (explanation_id, user_id, reaction),
        ).fetchone()
        if existing:
            conn.execute("DELETE FROM reactions WHERE id = ?", (existing["id"],))
            conn.commit()
            return False, None
        conn.execute(
            "INSERT INTO reactions (explanation_id, user_id, reaction) VALUES (?, ?, ?)",
            (explanation_id, user_id, reaction),
        )
        conn.commit()
        return True, None
    finally:
        conn.close()


def get_reactions(db_path, explanation_id):
    """Return {'like': n, 'helpful': n} counts for an explanation."""
    conn = get_connection(db_path)
    try:
        counts = {"like": 0, "helpful": 0}
        for row in conn.execute(
            "SELECT reaction, COUNT(*) AS n FROM reactions WHERE explanation_id = ? "
            "GROUP BY reaction",
            (explanation_id,),
        ).fetchall():
            counts[row["reaction"]] = row["n"]
        return counts
    finally:
        conn.close()


def get_user_reactions(db_path, explanation_id, user_id) -> set:
    """Which reactions the given user has active on an explanation."""
    conn = get_connection(db_path)
    try:
        return {r["reaction"] for r in conn.execute(
            "SELECT reaction FROM reactions WHERE explanation_id = ? AND user_id = ?",
            (explanation_id, user_id),
        ).fetchall()}
    finally:
        conn.close()


# ---- Reports / moderation ---------------------------------------------------
def report_explanation(db_path, explanation_id, reporter_id, reason, details=""):
    """Report an explanation to moderation. Returns (report_id, error)."""
    if reason not in ("spam", "offensive", "inaccurate", "other"):
        return None, "Invalid report reason."
    conn = get_connection(db_path)
    try:
        if not conn.execute(
            "SELECT id FROM explanations WHERE id = ?", (explanation_id,)
        ).fetchone():
            return None, "Explanation not found."
        cursor = conn.execute(
            "INSERT INTO reports (explanation_id, reporter_id, reason, details) "
            "VALUES (?, ?, ?, ?)",
            (explanation_id, reporter_id, reason, details.strip()[:1000]),
        )
        conn.commit()
        return cursor.lastrowid, None
    finally:
        conn.close()


def list_reports(db_path, status="open"):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT r.id, r.reason, r.details, r.status, r.created_at,
                      e.title AS explanation_title, e.id AS explanation_id,
                      u.username AS reporter_username
               FROM reports r
               JOIN explanations e ON e.id = r.explanation_id
               JOIN users u ON u.id = r.reporter_id
               WHERE r.status = ? ORDER BY r.created_at DESC""",
            (status,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def resolve_report(db_path, report_id, new_status, actor):
    """Mark a report resolved/dismissed. Admin-only."""
    if actor.get("role") != "admin":
        return "Only administrators can moderate reports."
    if new_status not in ("resolved", "dismissed"):
        return "Invalid status."
    conn = get_connection(db_path)
    try:
        cursor = conn.execute("UPDATE reports SET status = ? WHERE id = ?",
                              (new_status, report_id))
        conn.commit()
        if cursor.rowcount == 0:
            return "Report not found."
        return None
    finally:
        conn.close()


# ---- Tags ---------------------------------------------------------------------
def set_tags(db_path, explanation_id, tag_names):
    """Replace the tag set of an explanation with the given names."""
    conn = get_connection(db_path)
    try:
        conn.execute("DELETE FROM explanation_tags WHERE explanation_id = ?",
                     (explanation_id,))
        for name in tag_names:
            name = name.strip().lower()[:40]
            if not name:
                continue
            conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
            tag_id = conn.execute("SELECT id FROM tags WHERE name = ?",
                                  (name,)).fetchone()[0]
            conn.execute(
                "INSERT OR IGNORE INTO explanation_tags (explanation_id, tag_id) "
                "VALUES (?, ?)", (explanation_id, tag_id),
            )
        conn.commit()
    finally:
        conn.close()


def get_tags(db_path, explanation_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT t.name FROM tags t
               JOIN explanation_tags et ON et.tag_id = t.id
               WHERE et.explanation_id = ? ORDER BY t.name""",
            (explanation_id,),
        ).fetchall()
        return [r["name"] for r in rows]
    finally:
        conn.close()


def list_all_tags(db_path):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT t.name, COUNT(et.explanation_id) AS uses
               FROM tags t LEFT JOIN explanation_tags et ON et.tag_id = t.id
               GROUP BY t.id ORDER BY t.name"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---- Recently viewed ------------------------------------------------------------
def record_view(db_path, user_id, explanation_id):
    """Upsert into recently_viewed (one row per user/explanation)."""
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO recently_viewed (user_id, explanation_id) VALUES (?, ?) "
            "ON CONFLICT (user_id, explanation_id) "
            "DO UPDATE SET viewed_at = datetime('now')",
            (user_id, explanation_id),
        )
        conn.commit()
    finally:
        conn.close()


def list_recently_viewed(db_path, user_id, limit=5):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT e.id, e.title, s.name AS subject_name, rv.viewed_at
               FROM recently_viewed rv
               JOIN explanations e ON e.id = rv.explanation_id
               JOIN subjects s ON s.id = e.subject_id
               WHERE rv.user_id = ?
               ORDER BY rv.viewed_at DESC LIMIT ?""",
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---- Activity log ------------------------------------------------------------
def log_activity(db_path, user_id, action, detail=""):
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO activity_log (user_id, action, detail) VALUES (?, ?, ?)",
            (user_id, action, detail),
        )
        conn.commit()
    finally:
        conn.close()
    if action in ("view", "complete", "rate", "comment"):   # feeds streaks and the monthly leaderboard
        from services import study_service
        study_service.record_event(db_path, user_id, action, ref=detail)


def get_activity(db_path, user_id, days=30):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT action, created_at FROM activity_log
               WHERE user_id = ? AND created_at >= datetime('now', ?)
               ORDER BY created_at DESC""",
            (user_id, f"-{int(days)} days"),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---- Achievements ---------------------------------------------------------------
ACHIEVEMENT_DEFS = [
    ("first_explanation", "First Explanation", "Published your first explanation"),
    ("five_explanations", "Prolific Author", "Published five explanations"),
    ("first_rating", "Icebreaker", "Rated your first explanation"),
    ("ten_ratings", "Critical Thinker", "Rated ten explanations"),
    ("first_comment", "Conversation Starter", "Posted your first comment"),
    ("bookworm", "Bookworm", "Completed five explanations"),
    ("team_player", "Team Player", "Joined a study group"),
]


def ensure_achievements(db_path):
    """Insert achievement definitions (idempotent)."""
    conn = get_connection(db_path)
    try:
        for code, title, description in ACHIEVEMENT_DEFS:
            conn.execute(
                "INSERT OR IGNORE INTO achievements (code, title, description) "
                "VALUES (?, ?, ?)",
                (code, title, description),
            )
        conn.commit()
    finally:
        conn.close()


def award(db_path, user_id, code):
    """Grant an achievement if not already earned. Returns True when newly earned."""
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT id FROM achievements WHERE code = ?", (code,)).fetchone()
        if row is None:
            return False
        cursor = conn.execute(
            "INSERT OR IGNORE INTO user_achievements (user_id, achievement_id) "
            "VALUES (?, ?)", (user_id, row["id"]),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def check_and_award(db_path, user_id):
    """Recompute every achievement rule; award anything newly earned.

    Returns the list of newly earned achievement codes.
    """
    ensure_achievements(db_path)
    conn = get_connection(db_path)
    try:
        def count(sql, *params):
            row = conn.execute(sql, params).fetchone()
            return row[0] if row else 0

        earned = []
        if count("SELECT COUNT(*) FROM explanations WHERE author_id = ?", user_id) >= 1:
            earned.append("first_explanation")
        if count("SELECT COUNT(*) FROM explanations WHERE author_id = ?", user_id) >= 5:
            earned.append("five_explanations")
        if count("SELECT COUNT(*) FROM ratings WHERE student_id = ?", user_id) >= 1:
            earned.append("first_rating")
        if count("SELECT COUNT(*) FROM ratings WHERE student_id = ?", user_id) >= 10:
            earned.append("ten_ratings")
        if count("SELECT COUNT(*) FROM comments WHERE author_id = ?", user_id) >= 1:
            earned.append("first_comment")
        if count("SELECT COUNT(*) FROM completions WHERE user_id = ?", user_id) >= 5:
            earned.append("bookworm")
        if count("SELECT 1 FROM group_members WHERE user_id = ?", user_id) >= 1:
            earned.append("team_player")
    finally:
        conn.close()

    newly = [code for code in earned if award(db_path, user_id, code)]
    return newly


def list_user_achievements(db_path, user_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT a.code, a.title, a.description, a.icon,
                      ua.earned_at IS NOT NULL AS earned
               FROM achievements a
               LEFT JOIN user_achievements ua
                      ON ua.achievement_id = a.id AND ua.user_id = ?
               ORDER BY a.id""",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
