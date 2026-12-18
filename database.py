"""
Database layer for PeerLearn.

Handles SQLite connections, schema initialization, and demo data seeding.
All queries across the app use parameterized statements.
"""

import os
import sqlite3
from pathlib import Path

import bcrypt
from dotenv import load_dotenv

# Load local development settings before resolving the database path; deployment
# environment variables remain authoritative (python-dotenv does not override).
load_dotenv(Path(__file__).parent / ".env", override=False)

# Location of the SQLite database file.
# Tests override this path so the real data is never touched.
DB_PATH = Path(os.environ.get("PEERLEARN_DB_PATH", Path(__file__).parent / "data" / "peerlearn.db")).expanduser()
if not DB_PATH.is_absolute():
    DB_PATH = Path(__file__).parent / DB_PATH

# bcrypt cost factor (minimum required: 12)
BCRYPT_ROUNDS = 12


# ---------------------------------------------------------------------------------------------------------
# Backend selection
#   * SQLite  (default): local development, the test-suite and the old production database.
#   * PostgreSQL: set DATABASE_URL (Supabase Transaction Pooler, port 6543). Services call get_connection(None),
#     so the production app uses PostgreSQL while anything that passes an explicit SQLite path (scripts, tests,
#     the SQLite -> PostgreSQL migration reading the old file) keeps using SQLite.
# ---------------------------------------------------------------------------------------------------------
_pg_test = None    # (url, schema) while the PostgreSQL test-suite is running; set only by tests/conftest.py


def database_url() -> str:
    """The configured PostgreSQL URL ('' = use SQLite). Never returns a URL inside a pytest run (see below)."""
    if _pg_test:
        return _pg_test[0]
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return ""            # tests must never be able to reach a real (production) database through DATABASE_URL
    return os.environ.get("DATABASE_URL", "").strip()


def using_postgres(db_path=None) -> bool:
    """True when this call should go to PostgreSQL: always in PostgreSQL test mode, otherwise only when no explicit
    SQLite path is given and DATABASE_URL is set."""
    if _pg_test:
        return True
    return db_path is None and bool(database_url())


def get_connection(db_path=None):
    """Open a connection. SQLite: foreign keys + WAL. PostgreSQL: a pooled, sqlite3-compatible wrapper."""
    if using_postgres(db_path):
        import pg_compat
        if _pg_test:
            return pg_compat.connect_isolated(*_pg_test)
        try:
            pool_max = int(os.environ.get("PEERLEARN_PG_POOL_MAX", "5"))
        except ValueError:
            pool_max = 5
        return pg_compat.connect(database_url(), max_size=max(1, pool_max))
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.row_factory = sqlite3.Row
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    email         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('student', 'explainer', 'advisor', 'admin')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS subjects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT 'General',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS explanations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id  INTEGER NOT NULL,
    author_id   INTEGER NOT NULL,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    content     TEXT NOT NULL,
    views       INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (subject_id) REFERENCES subjects (id) ON DELETE CASCADE,
    FOREIGN KEY (author_id)  REFERENCES users (id)    ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ratings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    explanation_id INTEGER NOT NULL,
    student_id     INTEGER NOT NULL,
    score          INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (explanation_id, student_id),
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE,
    FOREIGN KEY (student_id)     REFERENCES users (id)        ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_explanations_subject ON explanations (subject_id);
CREATE INDEX IF NOT EXISTS idx_explanations_author  ON explanations (author_id);
CREATE INDEX IF NOT EXISTS idx_ratings_explanation  ON ratings (explanation_id);

-- Phase 2: saved explanations and completion tracking
CREATE TABLE IF NOT EXISTS bookmarks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL,
    explanation_id INTEGER NOT NULL,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, explanation_id),
    FOREIGN KEY (user_id)        REFERENCES users (id)        ON DELETE CASCADE,
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS completions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL,
    explanation_id INTEGER NOT NULL,
    completed_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, explanation_id),
    FOREIGN KEY (user_id)        REFERENCES users (id)        ON DELETE CASCADE,
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_bookmarks_user ON bookmarks (user_id);
CREATE INDEX IF NOT EXISTS idx_completions_user ON completions (user_id);

-- Phase 3: threaded discussion on explanations
CREATE TABLE IF NOT EXISTS comments (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    explanation_id INTEGER NOT NULL,
    author_id      INTEGER NOT NULL,
    parent_id      INTEGER,
    body           TEXT NOT NULL,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE,
    FOREIGN KEY (author_id)      REFERENCES users (id)        ON DELETE CASCADE,
    FOREIGN KEY (parent_id)      REFERENCES comments (id)     ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_comments_explanation ON comments (explanation_id);

-- Phase 7: in-app notifications
CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    message    TEXT NOT NULL,
    link       TEXT NOT NULL DEFAULT '',
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications (user_id);

-- Phase 2/3 extensions: reactions, reports, tags, recent views
CREATE TABLE IF NOT EXISTS reactions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    explanation_id INTEGER NOT NULL,
    user_id        INTEGER NOT NULL,
    reaction       TEXT NOT NULL CHECK (reaction IN ('like', 'helpful')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (explanation_id, user_id),
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)        REFERENCES users (id)        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reports (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    explanation_id INTEGER NOT NULL,
    reporter_id    INTEGER NOT NULL,
    reason         TEXT NOT NULL CHECK (reason IN ('spam', 'offensive', 'inaccurate', 'other')),
    details        TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved', 'dismissed')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE,
    FOREIGN KEY (reporter_id)    REFERENCES users (id)        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS explanation_tags (
    explanation_id INTEGER NOT NULL,
    tag_id         INTEGER NOT NULL,
    PRIMARY KEY (explanation_id, tag_id),
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id)         REFERENCES tags (id)         ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recently_viewed (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL,
    explanation_id INTEGER NOT NULL,
    viewed_at      TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, explanation_id),
    FOREIGN KEY (user_id)        REFERENCES users (id)        ON DELETE CASCADE,
    FOREIGN KEY (explanation_id) REFERENCES explanations (id) ON DELETE CASCADE
);

-- Phase 3: study groups
CREATE TABLE IF NOT EXISTS study_groups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    subject_id  INTEGER,
    owner_id    INTEGER NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (subject_id) REFERENCES subjects (id) ON DELETE SET NULL,
    FOREIGN KEY (owner_id)   REFERENCES users (id)    ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_members (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id  INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (group_id, user_id),
    FOREIGN KEY (group_id) REFERENCES study_groups (id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)  REFERENCES users (id)        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id   INTEGER NOT NULL,
    author_id  INTEGER NOT NULL,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (group_id)  REFERENCES study_groups (id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users (id)        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_message_files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id  INTEGER NOT NULL,
    group_id    INTEGER NOT NULL,
    stored_name TEXT NOT NULL,
    file_name   TEXT NOT NULL,
    mime        TEXT NOT NULL DEFAULT 'application/octet-stream',
    size        INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (message_id) REFERENCES group_messages (id) ON DELETE CASCADE,
    FOREIGN KEY (group_id)   REFERENCES study_groups (id)   ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_resources (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id   INTEGER NOT NULL,
    author_id  INTEGER NOT NULL,
    title      TEXT NOT NULL,
    url        TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (group_id)  REFERENCES study_groups (id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users (id)        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_announcements (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id   INTEGER NOT NULL,
    author_id  INTEGER NOT NULL,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (group_id)  REFERENCES study_groups (id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users (id)        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS group_sessions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id   INTEGER NOT NULL,
    creator_id INTEGER NOT NULL,
    title      TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (group_id)   REFERENCES study_groups (id) ON DELETE CASCADE,
    FOREIGN KEY (creator_id) REFERENCES users (id)        ON DELETE CASCADE
);

-- Phase 6: extended profiles
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id          INTEGER PRIMARY KEY,
    bio              TEXT NOT NULL DEFAULT '',
    university       TEXT NOT NULL DEFAULT '',
    major            TEXT NOT NULL DEFAULT '',
    interests        TEXT NOT NULL DEFAULT '',
    skills           TEXT NOT NULL DEFAULT '',
    avatar           TEXT NOT NULL DEFAULT 'graduate',
    profile_public   INTEGER NOT NULL DEFAULT 1,
    dark_mode        INTEGER NOT NULL DEFAULT 0 CHECK (dark_mode IN (0, 1)),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

-- Phase 7: notification preferences
CREATE TABLE IF NOT EXISTS notification_prefs (
    user_id           INTEGER PRIMARY KEY,
    notify_ratings    INTEGER NOT NULL DEFAULT 1,
    notify_comments   INTEGER NOT NULL DEFAULT 1,
    notify_replies    INTEGER NOT NULL DEFAULT 1,
    notify_groups     INTEGER NOT NULL DEFAULT 1,
    email_enabled     INTEGER NOT NULL DEFAULT 0 CHECK (email_enabled IN (0, 1)),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

-- Phase 5: learning activity log
CREATE TABLE IF NOT EXISTS activity_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    action     TEXT NOT NULL CHECK (action IN
      ('view', 'rate', 'comment', 'complete', 'bookmark', 'publish', 'join_group')),
    detail     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_activity_user ON activity_log (user_id, created_at);

-- Study streaks, daily productivity and the monthly leaderboard
CREATE TABLE IF NOT EXISTS study_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    kind       TEXT NOT NULL,
    points     INTEGER NOT NULL,
    day        TEXT NOT NULL,
    ref        TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_study_user_day ON study_events (user_id, day);
CREATE INDEX IF NOT EXISTS idx_study_day ON study_events (day);

-- Phase 2: achievements
CREATE TABLE IF NOT EXISTS achievements (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    code       TEXT NOT NULL UNIQUE,
    title      TEXT NOT NULL,
    description TEXT NOT NULL,
    icon       TEXT NOT NULL DEFAULT '\U0001F3C5'
);

-- GPA calculator: one row per semester, many courses per semester
CREATE TABLE IF NOT EXISTS gpa_terms (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS gpa_courses (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    term_id INTEGER NOT NULL,
    name    TEXT NOT NULL,
    credits REAL NOT NULL CHECK (credits > 0 AND credits <= 12),
    grade   TEXT NOT NULL,
    FOREIGN KEY (term_id) REFERENCES gpa_terms (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_gpa_terms_user ON gpa_terms (user_id);

CREATE TABLE IF NOT EXISTS user_achievements (
    user_id        INTEGER NOT NULL,
    achievement_id INTEGER NOT NULL,
    earned_at      TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, achievement_id),
    FOREIGN KEY (user_id)        REFERENCES users (id)        ON DELETE CASCADE,
    FOREIGN KEY (achievement_id) REFERENCES achievements (id) ON DELETE CASCADE
);
"""


POSTGRES_SCHEMA_FILE = Path(__file__).parent / "schema_postgres.sql"
_pg_ready: set = set()     # PostgreSQL URLs whose schema was already checked by this process


def init_db(db_path=None):
    """Create all tables and indexes (and migrate older SQLite databases in place).

    PostgreSQL: runs schema_postgres.sql, which is idempotent. It runs once per process (Streamlit calls init_db on
    every rerun and each round trip to a remote database costs time) under an advisory lock, so several sessions
    starting at once cannot collide while creating tables.
    """
    if using_postgres(db_path):
        key = (_pg_test or (database_url(),))
        if key in _pg_ready:
            return
        import pg_compat
        conn = get_connection(db_path)
        try:
            conn.execute("SELECT pg_advisory_xact_lock(?)", (pg_compat.SCHEMA_LOCK_KEY,))
            conn.run_script(POSTGRES_SCHEMA_FILE.read_text(encoding="utf-8"))
            conn.commit()
        finally:
            conn.close()
        _pg_ready.add(key)
        return
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
    finally:
        conn.close()


def _migrate(conn):
    """Add columns introduced in later phases if the database predates them.

    SQLite supports ADD COLUMN only; existing data is never touched.
    """
    user_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    migrations = {
        "account_status": "ALTER TABLE users ADD COLUMN account_status TEXT "
                          "NOT NULL DEFAULT 'active' "
                          "CHECK (account_status IN ('active', 'suspended'))",
    }
    for column, ddl in migrations.items():
        if column not in user_cols:
            conn.execute(ddl)

    # Existing installations may already have these tables but predate the
    # additional preferences; add nullable-safe defaults in place.
    for table, column, ddl in (
        ("user_profiles", "dark_mode", "ALTER TABLE user_profiles ADD COLUMN dark_mode INTEGER NOT NULL DEFAULT 0 CHECK (dark_mode IN (0, 1))"),
        ("user_profiles", "language", "ALTER TABLE user_profiles ADD COLUMN language TEXT NOT NULL DEFAULT 'en'"),
        ("user_profiles", "level", "ALTER TABLE user_profiles ADD COLUMN level TEXT NOT NULL DEFAULT ''"),
        ("user_profiles", "track", "ALTER TABLE user_profiles ADD COLUMN track TEXT NOT NULL DEFAULT ''"),
        ("user_profiles", "batch", "ALTER TABLE user_profiles ADD COLUMN batch TEXT NOT NULL DEFAULT ''"),
        ("gpa_courses", "retake", "ALTER TABLE gpa_courses ADD COLUMN retake INTEGER NOT NULL DEFAULT 0"),
        ("users", "must_change_password", "ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0"),
        ("users", "reset_requested_at", "ALTER TABLE users ADD COLUMN reset_requested_at TEXT"),
        ("users", "reset_hash", "ALTER TABLE users ADD COLUMN reset_hash TEXT"),
        ("users", "reset_expires", "ALTER TABLE users ADD COLUMN reset_expires TEXT"),
        ("notification_prefs", "email_enabled", "ALTER TABLE notification_prefs ADD COLUMN email_enabled INTEGER NOT NULL DEFAULT 0 CHECK (email_enabled IN (0, 1))"),
    ):
        columns = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in columns:
            conn.execute(ddl)


def hash_password(password: str) -> str:
    """Hash a password with bcrypt (cost factor 12)."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Check a plain password against its stored bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def seed_demo_data(db_path=None):
    """Insert clearly-labeled demonstration accounts and sample content.

    Local development convenience only — never real production data.
    """
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0:
            return  # already seeded

        demo_users = [
            ("admin", "admin@peerlearn.local", "admin123", "Site Administrator", "admin"),
            ("sara_student", "sara@peerlearn.local", "student123", "Sara Student", "student"),
            ("omar_explainer", "omar@peerlearn.local", "explainer123", "Omar Explainer", "explainer"),
            ("lina_advisor", "lina@peerlearn.local", "advisor123", "Lina Advisor", "advisor"),
        ]
        for username, email, password, full_name, role in demo_users:
            conn.execute(
                """INSERT INTO users (username, email, password_hash, full_name, role)
                   VALUES (?, ?, ?, ?, ?)""",
                (username, email, hash_password(password), full_name, role),
            )

        demo_subjects = [
            ("Data Structures", "Arrays, linked lists, trees, graphs, and hashing.", "Core CS"),
            ("Algorithms", "Sorting, searching, recursion, and algorithm analysis.", "Core CS"),
            ("Databases", "Relational modeling, SQL, and normalization.", "Core CS"),
            ("Operating Systems", "Processes, memory, scheduling, and concurrency.", "Systems"),
            ("Computer Networks", "Protocols, TCP/IP, and the layers of the internet.", "Systems"),
            ("Web Development", "HTML, CSS, JavaScript, and modern frameworks.", "Software"),
        ]
        for name, description, category in demo_subjects:
            conn.execute(
                "INSERT OR IGNORE INTO subjects (name, description, category) VALUES (?, ?, ?)",
                (name, description, category),
            )

        explainer_id = conn.execute(
            "SELECT id FROM users WHERE username = ?", ("omar_explainer",)
        ).fetchone()[0]
        ds_id = conn.execute(
            "SELECT id FROM subjects WHERE name = ?", ("Data Structures",)
        ).fetchone()[0]
        algo_id = conn.execute(
            "SELECT id FROM subjects WHERE name = ?", ("Algorithms",)
        ).fetchone()[0]
        db_id = conn.execute(
            "SELECT id FROM subjects WHERE name = ?", ("Databases",)
        ).fetchone()[0]

        demo_explanations = [
            (
                ds_id,
                "Understanding Big-O Notation in 5 Minutes",
                "A plain-language intro to time complexity with everyday analogies.",
                """# Understanding Big-O Notation

Big-O notation describes **how an algorithm slows down** as the input grows.

## The core idea

| Notation | Name | Everyday example |
|----------|------|------------------|
| O(1) | Constant | Finding your keys — you know where they are |
| O(log n) | Logarithmic | Looking up a word in a dictionary |
| O(n) | Linear | Reading every page of a book |
| O(n^2) | Quadratic | Shaking hands with everyone in a room |

## A code example

```python
def find_first_item(items):
    return items[0]        # O(1) — one step, no matter the size

def find_item(items, target):
    for item in items:     # O(n) — may check every item
        if item == target:
            return item
```

## Why it matters

Choosing an O(n log n) algorithm over an O(n^2) one can turn
hours of computation into seconds.
""",
            ),
            (
                ds_id,
                "Binary Trees Explained Simply",
                "Nodes, leaves, and traversals — with drawings in text form.",
                """# Binary Trees Explained Simply

A **binary tree** is a structure where each node has at most two children.

```
        8
       / \\
      3   10
     / \\    \\
    1   6    14
```

## Traversal in Python

```python
def inorder(node):
    if node is None:
        return
    inorder(node.left)
    print(node.value)
    inorder(node.right)
```

An *inorder* traversal of a binary **search** tree returns values in sorted order.
""",
            ),
            (
                algo_id,
                "Binary Search: The Fastest Way to Find Things",
                "Halve the search space every step and find items in logarithmic time.",
                """# Binary Search

Binary search finds an item in a **sorted** list by repeatedly halving the range.

```python
def binary_search(items, target):
    low, high = 0, len(items) - 1
    while low <= high:
        mid = (low + high) // 2
        if items[mid] == target:
            return mid
        elif items[mid] < target:
            low = mid + 1
        else:
            high = mid - 1
    return -1
```

## Key insight

Each comparison removes **half** of the remaining items,
so one million items need only about 20 steps.
""",
            ),
            (
                db_id,
                "SQL Joins Without the Headache",
                "INNER, LEFT, and FULL joins explained with small tables you can picture.",
                """# SQL Joins Without the Headache

Think of two tables: **students** and **courses**.

- `INNER JOIN` — only rows present in **both** tables.
- `LEFT JOIN` — all rows from the left table, matching right rows or NULL.
- `FULL JOIN` — every row from both sides.

```sql
SELECT students.name, courses.title
FROM students
LEFT JOIN courses ON courses.id = students.course_id;
```

This keeps students even when they have **not enrolled** in any course yet.
""",
            ),
        ]
        for subject_id, title, description, content in demo_explanations:
            conn.execute(
                """INSERT INTO explanations (subject_id, author_id, title, description, content, views)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (subject_id, explainer_id, title, description, content, 0),
            )

        # Demo ratings, bookmarks, and a comment thread (labeled demo content).
        student_id = conn.execute(
            "SELECT id FROM users WHERE username = ?", ("sara_student",)
        ).fetchone()[0]
        advisor_id = conn.execute(
            "SELECT id FROM users WHERE username = ?", ("lina_advisor",)
        ).fetchone()[0]
        exp_ids = [r[0] for r in conn.execute(
            "SELECT id FROM explanations ORDER BY id"
        ).fetchall()]

        for exp_id, score in [(exp_ids[0], 5), (exp_ids[1], 4), (exp_ids[2], 5)]:
            conn.execute(
                "INSERT INTO ratings (explanation_id, student_id, score) VALUES (?, ?, ?)",
                (exp_id, student_id, score),
            )
        conn.execute(
            "INSERT INTO ratings (explanation_id, student_id, score) VALUES (?, ?, ?)",
            (exp_ids[0], advisor_id, 4),
        )
        for exp_id in exp_ids[:2]:
            conn.execute(
                "INSERT INTO bookmarks (user_id, explanation_id) VALUES (?, ?)",
                (student_id, exp_id),
            )
        conn.execute(
            "INSERT INTO comments (explanation_id, author_id, body) VALUES (?, ?, ?)",
            (exp_ids[0], student_id, "This finally made Big-O click for me. Thank you!"),
        )
        conn.execute(
            """INSERT INTO notifications (user_id, message, link)
               VALUES (?, ?, ?)""",
            (explainer_id, "Sara Student rated your explanation 5 stars", ""),
        )

        # Demo study activity so the Progress page (streak, productivity, leaderboard) is not empty.
        from datetime import date, timedelta
        today = date.today()
        profiles = {student_id: ("L2", "cs", "2024"), explainer_id: ("L3", "cs", "2023"), advisor_id: ("L2", "it", "2024")}
        daily_xp = {student_id: [18, 25, 14, 30, 22], explainer_id: [20, 32, 28, 10], advisor_id: [12, 8, 16]}
        for uid, (level, track, batch) in profiles.items():
            conn.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (uid,))
            conn.execute("UPDATE user_profiles SET level=?, track=?, batch=? WHERE user_id=?", (level, track, batch, uid))
            pattern = daily_xp[uid]
            for back in range(0, 40):
                if uid == student_id and back == 0:
                    continue                      # Sara can earn today's XP herself and extend the streak
                if uid == advisor_id and back % 3 == 1:
                    continue
                xp = pattern[back % len(pattern)]
                conn.execute(
                    "INSERT INTO study_events (user_id, kind, points, day) VALUES (?, 'complete', ?, ?)",
                    (uid, xp, (today - timedelta(days=back)).isoformat()),
                )

        conn.commit()
    finally:
        conn.close()
