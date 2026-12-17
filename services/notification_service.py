"""In-app and optional SMTP email notification delivery."""

from database import get_connection

CATEGORY_PREFS = {
    "rating": "notify_ratings",
    "comment": "notify_comments",
    "reply": "notify_replies",
    "group": "notify_groups",
}


def email_delivery_configured():
    """True only when a complete SMTP configuration is present (SMTP_* or PEERLEARN_SMTP_* settings)."""
    from services import email_service
    return bool(email_service.get_email_status()["configured"])


def _send_email(recipient, message):
    """Send a notification email through the shared SMTP service; False if unavailable or rejected."""
    from services import email_service
    ok, _ = email_service.send_email(
        recipient, "PeerLearn notification", f"{message}\n\nSign in to PeerLearn to view the update.")
    return ok


def notify(db_path, user_id, message, link="", category="general"):
    """Create a preference-aware notification and optionally email the user."""
    if user_id is None:
        return
    conn = get_connection(db_path)
    try:
        conn.execute("INSERT OR IGNORE INTO notification_prefs (user_id) VALUES (?)", (user_id,))
        row = conn.execute(
            """SELECT u.email, p.notify_ratings, p.notify_comments, p.notify_replies,
                      p.notify_groups, p.email_enabled
               FROM users u JOIN notification_prefs p ON p.user_id=u.id WHERE u.id=?""",
            (user_id,),
        ).fetchone()
        if row is None:
            return
        category_pref = CATEGORY_PREFS.get(category)
        if category_pref and not row[category_pref]:
            return
        conn.execute(
            "INSERT INTO notifications (user_id, message, link) VALUES (?, ?, ?)",
            (user_id, str(message)[:1000], str(link)[:500]),
        )
        conn.commit()
        email, opted_in = row["email"], bool(row["email_enabled"])
    finally:
        conn.close()
    if opted_in and email and email_delivery_configured():
        _send_email(email, str(message)[:1000])


def notify_explanation_author(db_path, explanation_id, actor_id, message, category="general"):
    """Notify an explanation's author unless the actor is the author."""
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT author_id FROM explanations WHERE id = ?", (explanation_id,)).fetchone()
    finally:
        conn.close()
    if row and row["author_id"] != actor_id:
        notify(db_path, row["author_id"], message, category=category)


def list_notifications(db_path, user_id, limit=30):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT id, message, link, is_read, created_at FROM notifications
               WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT ?""",
            (user_id, max(1, min(int(limit), 200))),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def unread_count(db_path, user_id) -> int:
    conn = get_connection(db_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0", (user_id,)).fetchone()[0]
    finally:
        conn.close()


def mark_all_read(db_path, user_id):
    conn = get_connection(db_path)
    try:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()


def mark_read(db_path, user_id, notification_id):
    conn = get_connection(db_path)
    try:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?", (notification_id, user_id))
        conn.commit()
    finally:
        conn.close()
