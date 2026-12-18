"""Unit tests for the PostgreSQL compatibility layer. They need no database and always run."""
import pytest

import database
import pg_compat
from pg_compat import Row, UnsupportedSQL, translate

IDS = frozenset({"users", "group_members"})


def test_placeholders_and_percent_signs():
    assert translate("SELECT * FROM t WHERE a = ? AND b = ?", IDS, True)[0] == "SELECT * FROM t WHERE a = %s AND b = %s"
    # a literal % must be doubled when parameters are used, and left alone when they are not
    # a literal % is doubled; a LIKE without ESCAPE gets ESCAPE '' (SQLite has no escape character, PostgreSQL defaults to \\)
    assert translate("SELECT 1 FROM t WHERE a LIKE '50%' AND b = ?", IDS, True)[0].endswith("'50%%' ESCAPE '' AND b = %s")
    assert "'50%'" in translate("SELECT 1 FROM t WHERE a LIKE '50%'", IDS, False)[0]


def test_question_mark_inside_string_literal_is_not_a_placeholder():
    sql, _ = translate("SELECT 'what?' AS q WHERE x = ?", IDS, True)
    assert sql == "SELECT 'what?' AS q WHERE x = %s"


def test_datetime_now_translation():
    sql, _ = translate("UPDATE u SET a = datetime('now'), b = datetime('now', ?) WHERE id = ?", IDS, True)
    assert sql == "UPDATE u SET a = pl_now(), b = pl_now_plus(%s) WHERE id = %s"


def test_like_becomes_ilike_so_search_stays_case_insensitive():
    assert "ILIKE" in translate("SELECT 1 WHERE title LIKE ? ESCAPE '\\'", IDS, True)[0]


def test_insert_or_ignore_and_returning_id():
    sql, wants = translate("INSERT OR IGNORE INTO group_members (group_id, user_id) VALUES (?, ?)", IDS, True)
    assert sql.endswith("ON CONFLICT DO NOTHING RETURNING id") and wants
    sql, wants = translate("INSERT INTO subject_programs (a) VALUES (?)", IDS, True)   # no identity id column
    assert "RETURNING" not in sql and not wants
    sql, wants = translate("INSERT INTO users (a) VALUES (?) RETURNING id", IDS, True)  # already has RETURNING
    assert sql.count("RETURNING") == 1 and not wants


@pytest.mark.parametrize("bad", [
    "PRAGMA table_info(users)", "SELECT date('now')", "SELECT strftime('%Y', created_at) FROM t",
    "SELECT datetime('now', '-1 day')", "SELECT a FROM t ORDER BY a COLLATE NOCASE", "REPLACE INTO t VALUES (1)",
    "SELECT name FROM sqlite_master", "SELECT IFNULL(a, 0) FROM t",
])
def test_unknown_sqlite_syntax_fails_loudly(bad):
    with pytest.raises(UnsupportedSQL):
        translate(bad, IDS, False)


def test_column_called_date_is_not_mistaken_for_the_date_function():
    assert translate("SELECT d.date AS date FROM t d WHERE d.date >= ?", IDS, True)[0].startswith("SELECT d.date AS date")


def test_row_behaves_like_sqlite_row():
    row = Row(["id", "name"], (7, "Ada"))
    assert row["id"] == 7 and row[1] == "Ada" and row[0] == 7
    assert row.keys() == ["id", "name"] and dict(row) == {"id": 7, "name": "Ada"}
    assert tuple(row) == (7, "Ada") and list(row) == [7, "Ada"]
    with pytest.raises(IndexError):
        row["missing"]


def test_ssl_required_for_remote_hosts_only():
    supabase = "postgresql://postgres.abc:pw@aws-1-eu-west-2.pooler.supabase.com:6543/postgres"
    kw = pg_compat._connect_kwargs(supabase)
    assert kw["sslmode"] == "require"
    assert kw["prepare_threshold"] is None            # mandatory for the transaction pooler (port 6543)
    assert "sslmode" not in pg_compat._connect_kwargs("postgresql://postgres@localhost:5432/db")
    assert pg_compat._connect_kwargs(supabase + "?sslmode=verify-full".replace("?", "?"))  # explicit sslmode respected
    assert "sslmode" not in pg_compat._connect_kwargs(supabase + "?sslmode=verify-full")


def test_database_url_is_ignored_while_pytest_runs(monkeypatch):
    """A real DATABASE_URL in the environment must never let a test touch production."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:secret@db.example.com:6543/postgres")
    if database._pg_test:                       # PostgreSQL test mode legitimately sets its own URL
        pytest.skip("PostgreSQL test mode")
    assert database.database_url() == ""
    assert database.using_postgres(None) is False


def test_explicit_sqlite_path_always_means_sqlite(monkeypatch, tmp_path):
    monkeypatch.setattr(database, "database_url", lambda: "postgresql://x@y/z")
    if database._pg_test:
        pytest.skip("PostgreSQL test mode")
    assert database.using_postgres(tmp_path / "x.db") is False     # scripts/migration read the old file this way
    assert database.using_postgres(None) is True                   # the app itself -> PostgreSQL


def test_executescript_is_refused_on_postgres_wrapper():
    conn = pg_compat.PgConnection(raw=None)
    with pytest.raises(NotImplementedError):
        conn.executescript("CREATE TABLE x (a int)")
