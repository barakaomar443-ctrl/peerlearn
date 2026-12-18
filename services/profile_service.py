"""Profile service: public profiles, customization, and password changes."""

from database import get_connection, hash_password, verify_password
from utils.validators import validate_full_name, validate_password

AVATARS = ("graduate", "book", "lightbulb", "laptop", "atom", "star")
AVATAR_EMOJI = {"graduate": "🎓", "book": "📚", "lightbulb": "💡", "laptop": "💻", "atom": "⚛️", "star": "⭐"}
PROFILE_FIELDS = {"bio": 500, "university": 120, "major": 120, "interests": 300, "skills": 300}


def _ensure_settings(conn, user_id):
    conn.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (user_id,))
    conn.execute("INSERT OR IGNORE INTO notification_prefs (user_id) VALUES (?)", (user_id,))


def get_preferences(db_path, user_id):
    """Return persisted profile customization and notification settings."""
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            return None
        _ensure_settings(conn, user_id)
        conn.commit()
        profile = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
        prefs = conn.execute("SELECT * FROM notification_prefs WHERE user_id = ?", (user_id,)).fetchone()
        return {**dict(profile), **dict(prefs)}
    finally:
        conn.close()


def get_avatar_emoji(db_path, user_id) -> str:
    """The emoji of the profile icon the user picked (default: graduation cap)."""
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT avatar FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
        return AVATAR_EMOJI.get(row["avatar"] if row else "graduate", AVATAR_EMOJI["graduate"])
    finally:
        conn.close()


def update_customization(db_path, user_id, values, actor):
    """Update editable profile fields; only the owner or an administrator may do so."""
    if not actor or (actor.get("id") != user_id and actor.get("role") != "admin"):
        return "You can only edit your own profile."
    values = values or {}
    full_name = values.get("full_name", "")
    if error := validate_full_name(full_name):
        return error
    if values.get("avatar", "graduate") not in AVATARS:
        return "Choose a valid profile avatar."
    for field, limit in PROFILE_FIELDS.items():
        value = values.get(field, "")
        if not isinstance(value, str) or len(value.strip()) > limit:
            return f"{field.replace('_', ' ').capitalize()} must be {limit} characters or fewer."
    for flag in ("profile_public", "dark_mode"):
        if not isinstance(values.get(flag, flag == "profile_public"), bool):
            return "Profile visibility and dark mode must be enabled or disabled."

    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            return "Account not found."
        _ensure_settings(conn, user_id)
        conn.execute("UPDATE users SET full_name = ? WHERE id = ?", (full_name.strip(), user_id))
        conn.execute(
            """UPDATE user_profiles SET bio=?, university=?, major=?, interests=?, skills=?,
               avatar=?, profile_public=?, dark_mode=? WHERE user_id=?""",
            tuple(values.get(f, "").strip() for f in ("bio", "university", "major", "interests", "skills"))
            + (values.get("avatar", "graduate"), int(values.get("profile_public", True)),
               int(values.get("dark_mode", False)), user_id),
        )
        conn.commit()
        return None
    finally:
        conn.close()


def update_notification_preferences(db_path, user_id, values, actor):
    """Persist in-app and optional email notification flags for the account owner."""
    if not actor or actor.get("id") != user_id:
        return "You can only edit your own notification preferences."
    keys = ("notify_ratings", "notify_comments", "notify_replies", "notify_groups", "email_enabled")
    if any(not isinstance(values.get(key, False), bool) for key in keys):
        return "Notification settings must be enabled or disabled."
    conn = get_connection(db_path)
    try:
        _ensure_settings(conn, user_id)
        conn.execute(
            """UPDATE notification_prefs SET notify_ratings=?, notify_comments=?, notify_replies=?,
               notify_groups=?, email_enabled=? WHERE user_id=?""",
            tuple(int(values.get(key, False)) for key in keys) + (user_id,),
        )
        conn.commit()
        return None
    finally:
        conn.close()


def get_profile(db_path, user_id):
    """Return a public profile and contribution statistics."""
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            return None
        _ensure_settings(conn, user_id)
        row = conn.execute(
            """SELECT u.id, u.username, u.full_name, u.role, u.created_at,
                      p.bio, p.university, p.major, p.interests, p.skills, p.avatar,
                      p.profile_public, p.dark_mode
               FROM users u LEFT JOIN user_profiles p ON p.user_id=u.id WHERE u.id=?""",
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        profile = dict(row)
        profile["explanations"] = conn.execute(
            """SELECT e.id, e.title, e.views, s.name AS subject_name,
                      AVG(r.score) AS avg_rating, COUNT(r.id) AS rating_count
               FROM explanations e JOIN subjects s ON s.id=e.subject_id
               LEFT JOIN ratings r ON r.explanation_id=e.id
               WHERE e.author_id=? GROUP BY e.id, s.name ORDER BY e.created_at DESC""",
            (user_id,),
        ).fetchall()
        profile["total_views"] = sum(e["views"] for e in profile["explanations"])
        profile["comments_posted"] = conn.execute("SELECT COUNT(*) FROM comments WHERE author_id=?", (user_id,)).fetchone()[0]
        profile["ratings_given"] = conn.execute("SELECT COUNT(*) FROM ratings WHERE student_id=?", (user_id,)).fetchone()[0]
        profile["completions"] = conn.execute("SELECT COUNT(*) FROM completions WHERE user_id=?", (user_id,)).fetchone()[0]
        conn.commit()
        return profile
    finally:
        conn.close()


def update_profile(db_path, user_id, full_name, actor):
    """Backward-compatible display-name update."""
    if not actor or (actor.get("id") != user_id and actor.get("role") != "admin"):
        return "You can only edit your own profile."
    if error := validate_full_name(full_name):
        return error
    conn = get_connection(db_path)
    try:
        cursor = conn.execute("UPDATE users SET full_name=? WHERE id=?", (full_name.strip(), user_id))
        if cursor.rowcount == 0:
            return "Account not found."
        conn.commit()
        return None
    finally:
        conn.close()


def change_password(db_path, user_id, current_password, new_password):
    """Change password after verifying the current password."""
    if error := validate_password(new_password):
        return error
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT password_hash FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            return "Account not found."
        if not verify_password(current_password, row["password_hash"]):
            return "Your current password is incorrect."
        conn.execute("UPDATE users SET password_hash=?, must_change_password=0, reset_hash=NULL, reset_expires=NULL WHERE id=?", (hash_password(new_password), user_id))
        conn.commit()
        return None
    finally:
        conn.close()


def set_ui_prefs(db_path, user_id, dark_mode=None, language=None):
    """Persist theme and/or language for the account owner without touching other fields."""
    if language is not None and language not in ("en", "ar"):
        return "Unsupported language."
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            return "Account not found."
        _ensure_settings(conn, user_id)
        if dark_mode is not None:
            conn.execute("UPDATE user_profiles SET dark_mode=? WHERE user_id=?", (int(bool(dark_mode)), user_id))
        if language is not None:
            conn.execute("UPDATE user_profiles SET language=? WHERE user_id=?", (language, user_id))
        conn.commit()
        return None
    finally:
        conn.close()


def set_study_program(db_path, user_id, level, track, batch=None):
    """Save the student's level, track (department) and batch (e.g. 2024)."""
    from curriculum import LEVELS, TRACKS
    if level not in LEVELS and level != "":
        return "Choose a valid level."
    if track not in TRACKS and track != "":
        return "Choose a valid track."
    if batch is not None:
        batch = str(batch).strip()
        if len(batch) > 20 or not all(ch.isalnum() or ch in " -/" for ch in batch):
            return "Batch must be at most 20 letters or digits, e.g. 2024."
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            return "Account not found."
        _ensure_settings(conn, user_id)
        conn.execute("UPDATE user_profiles SET level=?, track=? WHERE user_id=?", (level, track, user_id))
        if batch is not None:
            conn.execute("UPDATE user_profiles SET batch=? WHERE user_id=?", (batch, user_id))
        conn.commit()
        return None
    finally:
        conn.close()
