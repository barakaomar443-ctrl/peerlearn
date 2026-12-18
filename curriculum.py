"""
Faculty curriculum: levels, tracks, and subjects.

Single source of truth for the subject catalog. `sync_curriculum()` is
idempotent and safe to run on every startup: it never deletes user content.
Old demo subjects are merged into their closest curriculum subject first.
"""

import database
from database import get_connection

# (level_key, track_key, [subjects])
CURRICULUM = [
    ("L1", "general", [
        "Introduction To Computer Science", "Electronics", "Math 1", "Math 0",
        "Physics", "General English Language", "Computer Law",
        "Interpersonal Communication",
    ]),
    ("L1", "ai_cyber", [
        "Creative Thinking and Problem Solving", "Digital Circuits",
        "Fundamentals of Programming", "Computer Networks", "Mathematics-1",
        "Math 0", "Communication & Negotiation Skills",
        "General English Language",
    ]),
    ("L2", "general", [
        "Object Oriented Programming", "Data Communications",
        "Computer Architecture", "Databases", "Social Context Of Computing",
        "Math III", "Probability and Statistics",
    ]),
    ("L2", "ai_cyber", [
        "Logic Design", "Database Systems", "Information Security",
        "Data Structures and Algorithms", "Introduction to Software Engineering",
        "Statistics & Probabilities",
    ]),
    ("L3", "cs", [
        "Image Processing", "Digital Signal Processing",
        "Computer Graphics Fundamentals", "Neural Networks",
        "Algorithm Design and Analysis", "Software Engineering",
    ]),
    ("L3", "is", [
        "Decision Support Systems", "Geographic Information System",
        "Introduction To Data Science", "Human Computer Interaction",
        "Software Engineering", "Information Security",
    ]),
    ("L3", "it", [
        "Software Engineering", "Digital Signal Processing", "Image Processing",
        "Human Computer Interaction", "Web Programming", "Network Programming",
    ]),
    ("L4", "cs", [
        "Advanced Database", "Speech Processing", "Machine Learning",
        "Wireless and Mobile Computing", "Data Mining",
        "Programming Language Design",
    ]),
    ("L4", "it", [
        "Advanced Database", "Network Analysis and Design",
        "Enterprise Architecture", "Wireless and Mobile Computing",
        "Speech Processing",
    ]),
    ("L4", "is", [
        "Advanced Database", "Enterprise Architecture", "Information Retrieval",
        "Data Mining", "Database Administration",
    ]),
]

LEVELS = {
    "L1": ("Level 1", "المستوى الأول"),
    "L2": ("Level 2", "المستوى الثاني"),
    "L3": ("Level 3", "المستوى الثالث"),
    "L4": ("Level 4", "المستوى الرابع"),
}
TRACKS = {
    "general": ("General", "عام"),
    "ai_cyber": ("AI & Cybersecurity", "الذكاء الاصطناعي والأمن السيبراني"),
    "cs": ("Computer Science", "علوم الحاسب"),
    "is": ("Information Systems", "نظم المعلومات"),
    "it": ("Information Technology", "تكنولوجيا المعلومات"),
}

# Old demo subject -> curriculum subject that inherits its explanations/groups.
LEGACY_MERGE = {
    "Data Structures": "Data Structures and Algorithms",
    "Algorithms": "Algorithm Design and Analysis",
    "Databases": "Databases",
    "Computer Networks": "Computer Networks",
}
LEGACY_DROP = ("Operating Systems", "Web Development")

SCHEMA = """
CREATE TABLE IF NOT EXISTS subject_programs (
    subject_id INTEGER NOT NULL,
    level      TEXT NOT NULL,
    track      TEXT NOT NULL,
    PRIMARY KEY (subject_id, level, track),
    FOREIGN KEY (subject_id) REFERENCES subjects (id) ON DELETE CASCADE
);
"""


def unique_subjects():
    """Ordered unique subject names with the first level they appear in."""
    seen = {}
    for level, _track, names in CURRICULUM:
        for n in names:
            seen.setdefault(n.lower(), (n, level))
    return list(seen.values())


_pg_synced: set = set()    # PostgreSQL targets already synced by this process


def _ensure_programs_table(conn, db_path):
    """SQLite: create subject_programs if missing. PostgreSQL: it is part of schema_postgres.sql (init_db)."""
    if not database.using_postgres(db_path):
        conn.executescript(SCHEMA)


def sync_curriculum(db_path=None):
    """Create/refresh curriculum subjects and their level/track mapping.

    On PostgreSQL this runs once per process (Streamlit reruns the script on every click and each query is a
    network round trip); it is idempotent, so running it again after a restart is harmless.
    """
    pg_key = (database._pg_test or (database.database_url(),)) if database.using_postgres(db_path) else None
    if pg_key is not None and pg_key in _pg_synced:
        return
    conn = get_connection(db_path)
    try:
        _ensure_programs_table(conn, db_path)
        ids = {}
        for name, level in unique_subjects():
            row = conn.execute("SELECT id FROM subjects WHERE name = ?", (name,)).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO subjects (name, description, category) VALUES (?, ?, ?)",
                    (name, "", LEVELS[level][0]),
                )
                ids[name.lower()] = cur.lastrowid
            else:
                ids[name.lower()] = row["id"]
        for level, track, names in CURRICULUM:
            for n in names:
                conn.execute(
                    "INSERT OR IGNORE INTO subject_programs (subject_id, level, track) VALUES (?, ?, ?)",
                    (ids[n.lower()], level, track),
                )
        # Move content from old demo subjects, then remove them.
        for old, new in LEGACY_MERGE.items():
            old_row = conn.execute("SELECT id FROM subjects WHERE name = ?", (old,)).fetchone()
            if old_row is None or old.lower() == new.lower():
                continue
            new_id = ids[new.lower()]
            conn.execute("UPDATE explanations SET subject_id = ? WHERE subject_id = ?", (new_id, old_row["id"]))
            conn.execute("UPDATE study_groups SET subject_id = ? WHERE subject_id = ?", (new_id, old_row["id"]))
            conn.execute("DELETE FROM subjects WHERE id = ?", (old_row["id"],))
        for old in LEGACY_DROP:
            row = conn.execute("SELECT id FROM subjects WHERE name = ?", (old,)).fetchone()
            if row is None:
                continue
            used = conn.execute("SELECT COUNT(*) FROM explanations WHERE subject_id = ?", (row["id"],)).fetchone()[0]
            if used == 0:  # never delete a subject that still holds explanations
                conn.execute("DELETE FROM subjects WHERE id = ?", (row["id"],))
        conn.commit()
        if pg_key is not None:
            _pg_synced.add(pg_key)
    finally:
        conn.close()


def programs_for(db_path=None):
    """Return {subject_id: [(level, track), ...]}."""
    conn = get_connection(db_path)
    try:
        _ensure_programs_table(conn, db_path)
        out = {}
        for r in conn.execute("SELECT subject_id, level, track FROM subject_programs"):
            out.setdefault(r["subject_id"], []).append((r["level"], r["track"]))
        return out
    finally:
        conn.close()
