"""Behaviour parity: these tests run on BOTH backends (SQLite by default, PostgreSQL with PEERLEARN_TEST_DATABASE_URL)
and must give identical answers, so the compatibility layer cannot silently change what a query means."""
import pytest

from database import get_connection


def _subjects(conn, *names):
    for n in names:
        conn.execute("INSERT INTO subjects (name, description, category) VALUES (?, '', 'T')", (n,))
    conn.commit()


def test_like_matches_case_insensitively(tmp_db):
    conn = get_connection(tmp_db)
    try:
        _subjects(conn, "Linear Algebra", "calculus")
        got = [r["name"] for r in conn.execute("SELECT name FROM subjects WHERE name LIKE ? ORDER BY name", ("%ALGEBRA%",))]
        assert got == ["Linear Algebra"]
    finally:
        conn.close()


def test_like_without_escape_clause_treats_backslash_literally(tmp_db):
    """SQLite has no escape character; PostgreSQL's default is a backslash. Both must match a literal backslash."""
    conn = get_connection(tmp_db)
    try:
        _subjects(conn, "a\\b", "ab", "50% off")
        assert [r["name"] for r in conn.execute("SELECT name FROM subjects WHERE name LIKE ?", ("%a\\b%",))] == ["a\\b"]
        assert [r["name"] for r in conn.execute("SELECT name FROM subjects WHERE name LIKE ?", ("50\\%%",))] == []
        # % and _ typed by the user stay wildcards, exactly as before
        assert [r["name"] for r in conn.execute("SELECT name FROM subjects WHERE name LIKE ?", ("50%",))] == ["50% off"]
    finally:
        conn.close()


def test_like_with_explicit_escape_is_unchanged(tmp_db):
    conn = get_connection(tmp_db)
    try:
        _subjects(conn, "100% sure", "1000 sure")
        got = [r["name"] for r in conn.execute("SELECT name FROM subjects WHERE name LIKE ? ESCAPE '\\'", ("100\\%%",))]
        assert got == ["100% sure"]
    finally:
        conn.close()


def test_rowcount_and_lastrowid(tmp_db):
    conn = get_connection(tmp_db)
    try:
        first = conn.execute("INSERT INTO subjects (name, description, category) VALUES ('A', '', 'T')")
        second = conn.execute("INSERT INTO subjects (name, description, category) VALUES ('B', '', 'T')")
        assert first.rowcount == 1 and second.lastrowid == first.lastrowid + 1
        assert conn.execute("UPDATE subjects SET category = 'U' WHERE category = 'T'").rowcount == 2
        assert conn.execute("UPDATE subjects SET category = 'U' WHERE name = 'nope'").rowcount == 0
        ignored = conn.execute("INSERT OR IGNORE INTO subjects (name, description, category) VALUES ('a', '', 'T')")
        assert ignored.rowcount == 0                      # duplicate (case-insensitive) is skipped, no error
        assert conn.execute("DELETE FROM subjects WHERE name = 'B'").rowcount == 1
    finally:
        conn.close()


def test_executemany_and_cursor_iteration(tmp_db):
    conn = get_connection(tmp_db)
    try:
        conn.executemany("INSERT INTO subjects (name, description, category) VALUES (?, '', 'T')",
                         [("s1",), ("s2",), ("s3",)])
        conn.commit()
        names = [row["name"] for row in conn.execute("SELECT name FROM subjects ORDER BY name")]
        assert names == ["s1", "s2", "s3"]
        cur = conn.execute("SELECT name FROM subjects ORDER BY name")
        assert [r[0] for r in cur.fetchmany(2)] == ["s1", "s2"] and cur.fetchone()[0] == "s3" and cur.fetchone() is None
        assert conn.executemany("INSERT INTO subjects (name, description, category) VALUES (?, '', 'T')", []) is not None
    finally:
        conn.close()


def test_uncommitted_work_is_discarded_on_close(tmp_db):
    c1 = get_connection(tmp_db)
    c1.execute("INSERT INTO subjects (name, description, category) VALUES ('ghost', '', 'T')")
    c1.close()                                            # no commit
    c2 = get_connection(tmp_db)
    try:
        assert c2.execute("SELECT COUNT(*) FROM subjects WHERE name = 'ghost'").fetchone()[0] == 0
    finally:
        c2.close()


def test_rollback_after_error_leaves_connection_usable(tmp_db):
    conn = get_connection(tmp_db)
    try:
        _subjects(conn, "dup")
        with pytest.raises(Exception):
            conn.execute("INSERT INTO subjects (name, description, category) VALUES ('DUP', '', 'T')")   # unique, nocase
        conn.rollback()
        assert conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0] == 1
    finally:
        conn.close()


def test_percent_signs_in_sql_text_with_and_without_params(tmp_db):
    conn = get_connection(tmp_db)
    try:
        _subjects(conn, "x")
        assert conn.execute("SELECT '100%' AS p FROM subjects WHERE name = ?", ("x",)).fetchone()["p"] == "100%"
        assert conn.execute("SELECT '100%' AS p FROM subjects").fetchone()["p"] == "100%"
        assert conn.execute("SELECT name FROM subjects WHERE name LIKE 'x%'", ()).fetchone()["name"] == "x"
    finally:
        conn.close()


def test_numeric_aggregates_are_plain_numbers(tmp_db):
    conn = get_connection(tmp_db)
    try:
        conn.execute("INSERT INTO users (username, email, password_hash, full_name, role) VALUES ('u','u@x.io','h','U','student')")
        conn.execute("INSERT INTO subjects (name, description, category) VALUES ('s', '', 'T')")
        conn.execute("INSERT INTO explanations (subject_id, author_id, title, content, views) VALUES (1, 1, 't', 'c', 3)")
        conn.commit()
        row = conn.execute("SELECT COUNT(*) AS c, SUM(views) AS s, AVG(views) AS a, ROUND(AVG(views), 2) AS r FROM explanations").fetchone()
        assert row["c"] == 1 and row["s"] == 3 and row["a"] == 3 and row["r"] == 3
        assert all(isinstance(row[k], (int, float)) for k in ("c", "s", "a", "r"))
    finally:
        conn.close()


def test_text_ordering_matches_sqlite(tmp_db):
    """SQLite sorts text by bytes (NOCASE for case-insensitive columns). PostgreSQL's default locale collation would
    reorder these lists; the schema's COLLATE "C" must keep the SQLite order on both backends."""
    conn = get_connection(tmp_db)
    try:
        for name, cat in [("b", "b"), ("A", "A"), ("c", "a"), ("Data Structures", "B"), ("Databases", "_x"), ("Zeta", "Z")]:
            conn.execute("INSERT INTO subjects (name, description, category) VALUES (?, '', ?)", (name, cat))
        conn.commit()
        by_name = [r["name"] for r in conn.execute("SELECT name FROM subjects ORDER BY name")]
        assert by_name == ["A", "b", "c", "Data Structures", "Databases", "Zeta"]          # NOCASE order, space before 'b'
        by_category = [r["category"] for r in conn.execute("SELECT category FROM subjects ORDER BY category")]
        assert by_category == ["A", "B", "Z", "_x", "a", "b"]                                # plain byte order
    finally:
        conn.close()
