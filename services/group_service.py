"""
Study groups service (Phase 3): creation, membership, discussions,
resources, announcements, and scheduled sessions.

Permission model (enforced here):
    - Any signed-in user may create a group; the creator becomes owner.
    - Only the owner (or an admin) may delete the group, post
      announcements, or remove members.
    - Only members may post messages, add resources, or schedule sessions.
    - Owners are implicitly members.
"""

from database import get_connection
from services import file_service

GROUP_LIST_QUERY = """
SELECT g.id, g.name, g.description, g.created_at, g.owner_id,
       s.name AS subject_name, u.full_name AS owner_name,
       (SELECT COUNT(*) FROM group_members m WHERE m.group_id = g.id) AS member_count
FROM study_groups g
JOIN users u ON u.id = g.owner_id
LEFT JOIN subjects s ON s.id = g.subject_id
"""


def create_group(db_path, name, description, subject_id, owner_id):
    """Create a group and add the creator as owner-member."""
    if not name or not name.strip():
        return None, "Group name is required."
    if len(name.strip()) > 80:
        return None, "Group name must be 80 characters or fewer."

    conn = get_connection(db_path)
    try:
        if conn.execute("SELECT id FROM study_groups WHERE name = ?",
                        (name.strip(),)).fetchone():
            return None, "A group with that name already exists."
        cursor = conn.execute(
            "INSERT INTO study_groups (name, description, subject_id, owner_id) "
            "VALUES (?, ?, ?, ?)",
            (name.strip(), description.strip(), subject_id, owner_id),
        )
        group_id = cursor.lastrowid
        conn.execute(
            "INSERT INTO group_members (group_id, user_id) VALUES (?, ?)",
            (group_id, owner_id),
        )
        conn.commit()
        return get_group(db_path, group_id), None
    finally:
        conn.close()


def get_group(db_path, group_id):
    conn = get_connection(db_path)
    try:
        row = conn.execute(GROUP_LIST_QUERY + " WHERE g.id = ?",
                           (group_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_groups(db_path, search=""):
    conn = get_connection(db_path)
    try:
        sql = GROUP_LIST_QUERY
        params = []
        if search and search.strip():
            sql += " WHERE g.name LIKE ? OR g.description LIKE ?"
            term = f"%{search.strip()}%"
            params = [term, term]
        sql += " ORDER BY g.created_at DESC"
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def join_group(db_path, group_id, user_id):
    conn = get_connection(db_path)
    try:
        if not conn.execute("SELECT id FROM study_groups WHERE id = ?",
                            (group_id,)).fetchone():
            return "Group not found."
        conn.execute(
            "INSERT OR IGNORE INTO group_members (group_id, user_id) VALUES (?, ?)",
            (group_id, user_id),
        )
        conn.commit()
        return None
    finally:
        conn.close()


def leave_group(db_path, group_id, user_id):
    """Leave a group. The owner cannot leave their own group."""
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?",
                             (group_id,)).fetchone()
        if group is None:
            return "Group not found."
        if group["owner_id"] == user_id:
            return "Owners cannot leave their own group. Delete it instead."
        conn.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?",
                     (group_id, user_id))
        conn.commit()
        return None
    finally:
        conn.close()


def delete_group(db_path, group_id, actor):
    """Owner or admin may delete a group and all its content."""
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?",
                             (group_id,)).fetchone()
        if group is None:
            return "Group not found."
        if group["owner_id"] != actor["id"] and actor["role"] != "admin":
            return "Only the group owner can delete this group."
        conn.execute("DELETE FROM study_groups WHERE id = ?", (group_id,))
        conn.commit()
        file_service.delete_group_files(db_path, group_id)
        return None
    finally:
        conn.close()


def is_member(db_path, group_id, user_id) -> bool:
    """Membership includes being the owner."""
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?",
                             (group_id,)).fetchone()
        if group is None:
            return False
        if group["owner_id"] == user_id:
            return True
        return conn.execute(
            "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        ).fetchone() is not None
    finally:
        conn.close()


def is_owner(db_path, group_id, user_id, actor_role="") -> bool:
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?",
                             (group_id,)).fetchone()
        return bool(group and (group["owner_id"] == user_id or actor_role == "admin"))
    finally:
        conn.close()


def list_members(db_path, group_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT u.id, u.username, u.full_name, u.role, m.joined_at
               FROM group_members m JOIN users u ON u.id = m.user_id
               WHERE m.group_id = ? ORDER BY m.joined_at""",
            (group_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def my_groups(db_path, user_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT g.id, g.name, g.description, s.name AS subject_name,
                      (SELECT COUNT(*) FROM group_members m WHERE m.group_id = g.id) AS member_count
               FROM study_groups g
               LEFT JOIN subjects s ON s.id = g.subject_id
               WHERE g.owner_id = ?
                  OR g.id IN (SELECT group_id FROM group_members WHERE user_id = ?)
               ORDER BY g.created_at DESC""",
            (user_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def remove_member(db_path, group_id, actor, target_user_id):
    """Owner (or admin) removes a member. Cannot remove the owner."""
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?",
                             (group_id,)).fetchone()
        if group is None:
            return "Group not found."
        if group["owner_id"] != actor["id"] and actor["role"] != "admin":
            return "Only the group owner can remove members."
        if target_user_id == group["owner_id"]:
            return "The owner cannot be removed."
        conn.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?",
                     (group_id, target_user_id))
        conn.commit()
        return None
    finally:
        conn.close()


# ---- Group content (members only) ----------------------------------------
def _require_member(conn, group_id, actor):
    group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?",
                         (group_id,)).fetchone()
    if group is None:
        return "Group not found."
    if group["owner_id"] == actor["id"] or actor["role"] == "admin":
        return None
    if conn.execute(
        "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?",
        (group_id, actor["id"]),
    ).fetchone() is None:
        return "Join this group to participate."
    return None


def post_message(db_path, group_id, actor, body, files=None):
    """Post a chat message, optionally with attachments.

    `files` is a list of (file_name, bytes) pairs. A message needs text or at least
    one file. Returns an error message, or None on success.
    """
    body = (body or "").strip()
    files = list(files or [])
    if not body and not files:
        return "Message cannot be empty."
    if len(files) > file_service.max_files_per_message():
        return f"You can attach up to {file_service.max_files_per_message()} files per message."
    for name, data in files:
        if error := file_service.validate_upload(name, len(data)):
            return error

    conn = get_connection(db_path)
    saved = []
    try:
        if error := _require_member(conn, group_id, actor):
            return error
        cursor = conn.execute(
            "INSERT INTO group_messages (group_id, author_id, body) VALUES (?, ?, ?)",
            (group_id, actor["id"], body[:2000]),
        )
        message_id = cursor.lastrowid
        for name, data in files:
            display = file_service.safe_name(name)
            stored = file_service.save_group_file(db_path, group_id, display, data)
            saved.append(stored)
            conn.execute(
                "INSERT INTO group_message_files "
                "(message_id, group_id, stored_name, file_name, mime, size) VALUES (?, ?, ?, ?, ?, ?)",
                (message_id, group_id, stored, display, file_service.guess_mime(display), len(data)),
            )
        conn.commit()
        return None
    except Exception:
        conn.rollback()
        for stored in saved:
            file_service.delete_group_file(db_path, group_id, stored)
        raise
    finally:
        conn.close()


def list_messages(db_path, group_id, limit=50):
    """Newest-first messages; each has a `files` list (metadata only, never paths)."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT gm.id, gm.author_id, gm.body, gm.created_at, u.full_name AS author_name
               FROM group_messages gm JOIN users u ON u.id = gm.author_id
               WHERE gm.group_id = ? ORDER BY gm.created_at DESC, gm.id DESC LIMIT ?""",
            (group_id, limit),
        ).fetchall()
        messages = [dict(r) | {"files": []} for r in rows]
        if messages:
            ids = [m["id"] for m in messages]
            marks = ",".join("?" * len(ids))
            by_id = {m["id"]: m for m in messages}
            for f in conn.execute(
                f"SELECT id, message_id, file_name, mime, size FROM group_message_files "
                f"WHERE message_id IN ({marks}) ORDER BY id",
                ids,
            ).fetchall():
                by_id[f["message_id"]]["files"].append(
                    {"id": f["id"], "name": f["file_name"], "mime": f["mime"], "size": f["size"],
                     "kind": file_service.kind_of(f["file_name"])}
                )
        return messages
    finally:
        conn.close()


def delete_message(db_path, group_id, actor, message_id):
    """Delete a chat message (and its attachments). Allowed for its author, the group owner and admins."""
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?", (group_id,)).fetchone()
        if group is None:
            return "Group not found."
        msg = conn.execute("SELECT author_id FROM group_messages WHERE id = ? AND group_id = ?",
                           (message_id, group_id)).fetchone()
        if msg is None:
            return "Message not found."
        if msg["author_id"] != actor["id"] and group["owner_id"] != actor["id"] and actor["role"] != "admin":
            return "You can only delete your own messages."
        stored = [r["stored_name"] for r in conn.execute(
            "SELECT stored_name FROM group_message_files WHERE message_id = ?", (message_id,)).fetchall()]
        conn.execute("DELETE FROM group_message_files WHERE message_id = ?", (message_id,))
        conn.execute("DELETE FROM group_messages WHERE id = ?", (message_id,))
        conn.commit()
    finally:
        conn.close()
    for name in stored:
        file_service.delete_group_file(db_path, group_id, name)
    return None


def read_attachment(db_path, group_id, file_id, actor):
    """Return (name, mime, bytes) of an attachment, or (None, error, None).

    Only members of the group (and admins) may read its files.
    """
    conn = get_connection(db_path)
    try:
        if error := _require_member(conn, group_id, actor):
            return None, error, None
        row = conn.execute(
            "SELECT stored_name, file_name, mime FROM group_message_files WHERE id = ? AND group_id = ?",
            (file_id, group_id),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None, "File not found.", None
    data = file_service.read_group_file(db_path, group_id, row["stored_name"])
    if data is None:
        return None, "File is no longer available.", None
    return row["file_name"], row["mime"], data


def add_resource(db_path, group_id, actor, title, url):
    if not title or not title.strip():
        return "Resource title is required."
    if not url or not url.strip():
        return "Resource URL is required."
    conn = get_connection(db_path)
    try:
        if error := _require_member(conn, group_id, actor):
            return error
        conn.execute(
            "INSERT INTO group_resources (group_id, author_id, title, url) "
            "VALUES (?, ?, ?, ?)",
            (group_id, actor["id"], title.strip()[:150], url.strip()[:500]),
        )
        conn.commit()
        return None
    finally:
        conn.close()


def list_resources(db_path, group_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT gr.id, gr.title, gr.url, gr.created_at,
                      u.full_name AS author_name
               FROM group_resources gr JOIN users u ON u.id = gr.author_id
               WHERE gr.group_id = ? ORDER BY gr.created_at DESC""",
            (group_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def post_announcement(db_path, group_id, actor, body):
    if not body or not body.strip():
        return "Announcement cannot be empty."
    conn = get_connection(db_path)
    try:
        group = conn.execute("SELECT owner_id FROM study_groups WHERE id = ?", (group_id,)).fetchone()
        if group is None:
            return "Group not found."
        if group["owner_id"] != actor["id"] and actor["role"] != "admin":
            return "Only the group owner can post announcements."
        conn.execute(
            "INSERT INTO group_announcements (group_id, author_id, body) VALUES (?, ?, ?)",
            (group_id, actor["id"], body.strip()[:2000]),
        )
        members = conn.execute(
            """SELECT user_id FROM group_members WHERE group_id = ?
               UNION SELECT owner_id FROM study_groups WHERE id = ?""",
            (group_id, group_id),
        ).fetchall()
        group_name = conn.execute("SELECT name FROM study_groups WHERE id = ?", (group_id,)).fetchone()["name"]
        recipients = [m["user_id"] for m in members if m["user_id"] != actor["id"]]
        conn.commit()
    finally:
        conn.close()
    from services import notification_service
    for recipient in recipients:
        notification_service.notify(db_path, recipient, f"New announcement in {group_name}", category="group")
    return None


def list_announcements(db_path, group_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT ga.id, ga.body, ga.created_at, u.full_name AS author_name
               FROM group_announcements ga JOIN users u ON u.id = ga.author_id
               WHERE ga.group_id = ? ORDER BY ga.created_at DESC""",
            (group_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def schedule_session(db_path, group_id, actor, title, scheduled_at):
    if not title or not title.strip():
        return "Session title is required."
    if not scheduled_at:
        return "Please pick a date and time."
    conn = get_connection(db_path)
    try:
        if error := _require_member(conn, group_id, actor):
            return error
        conn.execute(
            "INSERT INTO group_sessions (group_id, creator_id, title, scheduled_at) "
            "VALUES (?, ?, ?, ?)",
            (group_id, actor["id"], title.strip()[:150], scheduled_at),
        )
        conn.commit()
        return None
    finally:
        conn.close()


def list_sessions(db_path, group_id):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """SELECT gs.id, gs.title, gs.scheduled_at,
                      u.full_name AS creator_name
               FROM group_sessions gs JOIN users u ON u.id = gs.creator_id
               WHERE gs.group_id = ? ORDER BY gs.scheduled_at ASC""",
            (group_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def add_member_by_username(db_path, group_id, actor, username):
    """Any member can add another registered user to the group."""
    username = (username or "").strip().lstrip("@")
    if not username:
        return "Enter a username."
    conn = get_connection(db_path)
    try:
        if error := _require_member(conn, group_id, actor):
            return error
        user = conn.execute(
            "SELECT id, full_name FROM users WHERE username = ? AND account_status = 'active'",
            (username,),
        ).fetchone()
        if user is None:
            return "No active user with that username."
        if conn.execute("SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?",
                        (group_id, user["id"])).fetchone():
            return "That user is already in the group."
        group = conn.execute("SELECT name FROM study_groups WHERE id = ?", (group_id,)).fetchone()
        conn.execute("INSERT INTO group_members (group_id, user_id) VALUES (?, ?)", (group_id, user["id"]))
        conn.commit()
    finally:
        conn.close()
    from services import notification_service
    notification_service.notify(
        db_path, user["id"],
        f"{actor['full_name']} added you to the study group '{group['name']}'.",
        category="group",
    )
    return None


MEET_PREFIXES = ("https://meet.google.com/",)


def post_meeting_link(db_path, group_id, actor, link):
    """Validate a Google Meet link and post it to the group chat."""
    link = (link or "").strip()
    if not link.startswith(MEET_PREFIXES) or " " in link or len(link) > 200:
        return "Paste a valid Google Meet link (https://meet.google.com/...)."
    return post_message(db_path, group_id, actor, f"\U0001F4F9 Google Meet: {link}")


def list_messages_chronological(db_path, group_id, limit=80):
    """Oldest-first messages for chat display (the newest `limit` messages)."""
    return list(reversed(list_messages(db_path, group_id, limit=limit)))
