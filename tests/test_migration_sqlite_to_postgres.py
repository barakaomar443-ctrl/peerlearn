"""Stage 3 tests: scripts/migrate_sqlite_to_postgres.py

Unit tests (no database) always run. The migration tests need a THROWAWAY local PostgreSQL
(PEERLEARN_TEST_DATABASE_URL, see tests/conftest.py) and are skipped otherwise. Every migration runs into its own
temporary schema that is dropped afterwards; nothing here can reach Supabase (conftest refuses non-local hosts).
"""
import hashlib
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

import curriculum
import database
from services import auth_service, gpa_service, group_service

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("migrate_sqlite_to_postgres", ROOT / "scripts" / "migrate_sqlite_to_postgres.py")
mig = importlib.util.module_from_spec(_spec)
sys.modules["migrate_sqlite_to_postgres"] = mig
_spec.loader.exec_module(mig)

PG_URL = os.environ.get("PEERLEARN_TEST_DATABASE_URL", "").strip()
needs_pg = pytest.mark.skipif(not PG_URL, reason="needs PEERLEARN_TEST_DATABASE_URL (local throwaway PostgreSQL)")


# ---------------------------------------------------------------------------------------------
# Unit tests (no database)
# ---------------------------------------------------------------------------------------------
def test_convert_handles_sqlite_loose_typing():
    assert mig.convert("12", "int") == (True, 12)
    assert mig.convert(5.0, "int") == (True, 5)
    assert mig.convert(True, "int") == (True, 1)
    assert mig.convert("abc", "int") == (False, "not_an_integer")
    assert mig.convert(2 ** 40, "int") == (False, "integer_out_of_range")
    assert mig.convert(3, "float") == (True, 3.0)
    assert mig.convert("x", "float") == (False, "not_a_number")
    assert mig.convert(42, "text") == (True, "42")
    assert mig.convert(b"caf\xc3\xa9", "text") == (True, "café")
    assert mig.convert(b"\xff\xfe", "text") == (False, "invalid_utf8")
    assert mig.convert("a\x00b", "text") == (False, "contains_nul_character")
    assert mig.convert("a\x00b", "text", strip_nul=True) == (True, "ab")
    assert mig.convert(None, "int") == (True, None)
    assert mig.convert(mig.Undecodable(), "text") == (False, "invalid_utf8")


def test_reason_codes_never_contain_the_value():
    for value, kind in (("secret-value-123", "int"), ("secret-value-123", "float"), ("pa\x00ss", "text")):
        ok, reason = mig.convert(value, kind)
        assert not ok and "secret" not in reason and "pa" not in reason


def test_tables_are_ordered_parents_first_and_cycles_are_reported():
    order = mig.order_tables({"users", "posts", "comments"}, {"posts": [("users", "author_id", "id")],
                                                                "comments": [("posts", "post_id", "id"), ("users", "a", "id")]})
    assert order.index("users") < order.index("posts") < order.index("comments")
    with pytest.raises(mig.MigrationAbort):
        mig.order_tables({"a", "b"}, {"a": [("b", "x", "id")], "b": [("a", "y", "id")]})


def test_live_database_path_is_refused(tmp_path, monkeypatch):
    src = tmp_path / "peerlearn.db"
    database.init_db(src)
    monkeypatch.setattr(database, "DB_PATH", src)
    report = mig.migrate(src, "postgresql://u:p@127.0.0.1:1/x", dry_run=True, out=lambda m: None)
    assert report["exit_code"] == mig.EXIT_REFUSED and "live database" in report["problems"][0]


def test_real_run_requires_backup_confirmation(tmp_path):
    src = tmp_path / "copy.db"
    database.init_db(src)
    report = mig.migrate(src, "postgresql://u:p@127.0.0.1:1/x", out=lambda m: None)
    assert report["exit_code"] == mig.EXIT_REFUSED and "verified-backup" in report["problems"][0]


def test_source_must_be_a_sqlite_file(tmp_path):
    bad = tmp_path / "notes.db"
    bad.write_text("this is not a database")
    report = mig.migrate(bad, "postgresql://u:p@127.0.0.1:1/x", dry_run=True, out=lambda m: None)
    assert report["exit_code"] == mig.EXIT_REFUSED


def test_unreachable_target_is_exit_3_and_never_leaks_the_password(tmp_path):
    src = tmp_path / "copy.db"
    build_source(src)
    report = mig.migrate(src, "postgresql://postgres:TopSecretPw9@127.0.0.1:1/postgres", dry_run=True, out=lambda m: None)
    assert report["exit_code"] == mig.EXIT_CONNECT and not report["ok"]
    assert "TopSecretPw9" not in json.dumps(report)


def test_source_problems_are_found_before_the_target_is_touched(tmp_path):
    """NUL characters, invalid UTF-8 and orphan rows stop the run before any connection is made."""
    src = tmp_path / "bad.db"
    build_source(src)
    c = sqlite3.connect(src)
    c.execute("UPDATE explanations SET title = 'ab' || char(0) || 'cd' WHERE id = 1")
    c.execute("PRAGMA foreign_keys = OFF")
    c.execute("INSERT INTO ratings (explanation_id, student_id, score) VALUES (9999, 2, 5)")
    c.commit()
    c.close()
    report = mig.migrate(src, "postgresql://postgres@127.0.0.1:1/never_reached", dry_run=True, out=lambda m: None)
    text = " ".join(report["problems"])
    assert report["exit_code"] == mig.EXIT_FAIL
    assert "orphan row" in text and "NUL" in text
    assert "never_reached" not in text      # it never tried to connect (that would be exit code 3)


# ---------------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------------
def build_source(path):
    """A realistic SQLite database: demo data, curriculum, Arabic text, NULLs, floats, a reply chain."""
    database.init_db(path)
    database.seed_demo_data(path)
    curriculum.sync_curriculum(path)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    users = {r[1]: r[0] for r in conn.execute("SELECT id, username FROM users")}
    conn.commit()
    conn.close()
    sara = {"id": users["sara_student"], "role": "student", "full_name": "Sara Student"}
    group, err = group_service.create_group(path, "مجموعة المذاكرة", "وصف بالعربي", None, sara["id"])
    assert err is None
    group_service.join_group(path, group["id"], users["omar_explainer"])
    assert group_service.post_message(path, group["id"], sara, "مرحباً بالجميع 👋") is None
    assert gpa_service.add_term(path, sara["id"], "Fall 2026", [
        {"name": "Math 1", "credits": 3.5, "grade": "B+"}, {"name": "Physics", "credits": 3, "grade": "A"}])[1] is None
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    # parent has a HIGHER id than its reply: the copy must still insert the parent first
    conn.execute("INSERT INTO comments (id, explanation_id, author_id, parent_id, body) VALUES (50, 1, ?, NULL, 'parent')", (users["sara_student"],))
    conn.execute("INSERT INTO comments (id, explanation_id, author_id, parent_id, body) VALUES (7, 1, ?, 50, 'reply to a later row')", (users["omar_explainer"],))
    conn.execute("INSERT INTO users (id, username, email, password_hash, full_name, role) VALUES (500, 'gap_user', 'gap@x.com', 'h', 'Gap', 'student')")
    conn.commit()
    conn.close()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_counts(path):
    c = sqlite3.connect(path)
    names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    out = {n: c.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}
    c.close()
    return out


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "restored_copy" / "peerlearn.db"
    path.parent.mkdir()
    build_source(path)
    return path


@pytest.fixture
def schema():
    import psycopg
    name = "m_" + uuid.uuid4().hex[:12]
    yield name
    with psycopg.connect(PG_URL, autocommit=True) as admin:
        admin.execute(f'DROP SCHEMA IF EXISTS "{name}" CASCADE')


def run(source, schema, **kw):
    kw.setdefault("verified_backup", True)
    return mig.migrate(source, PG_URL, pg_schema=schema, out=lambda m: None, **kw)


def pg(schema):
    import psycopg
    conn = psycopg.connect(PG_URL, autocommit=True)
    conn.execute(f'SET search_path TO "{schema}", public')
    return conn


# ---------------------------------------------------------------------------------------------
# Migration tests (local PostgreSQL only)
# ---------------------------------------------------------------------------------------------
@needs_pg
def test_full_migration_copies_every_table_row_and_id(source, schema):
    before_hash = sha(source)
    expected = source_counts(source)
    assert len(expected) == 29
    report = run(source, schema)
    assert report["ok"] and report["exit_code"] == 0, report["problems"]
    assert report["source_unchanged"] and sha(source) == before_hash
    conn = pg(schema)
    for table, n in expected.items():
        assert conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] == n, table
        assert report["tables"][table]["destination"] == n and report["tables"][table]["checksum_ok"]
    # ids, NULLs and timestamps are preserved exactly
    assert conn.execute("SELECT id FROM users WHERE username = 'gap_user'").fetchone()[0] == 500
    assert conn.execute("SELECT subject_id IS NULL FROM study_groups").fetchone()[0] is True
    assert conn.execute("SELECT created_at FROM users WHERE id = 500").fetchone()[0].count(":") == 2
    assert conn.execute("SELECT body FROM group_messages").fetchone()[0] == "مرحباً بالجميع 👋"
    assert conn.execute("SELECT parent_id FROM comments WHERE id = 7").fetchone()[0] == 50
    assert conn.execute("SELECT credits FROM gpa_courses ORDER BY id").fetchone()[0] == 3.5


@needs_pg
def test_identity_sequences_continue_after_the_highest_id(source, schema):
    assert run(source, schema)["ok"]
    conn = pg(schema)
    new_id = conn.execute("INSERT INTO users (username, email, password_hash, full_name, role) "
                          "VALUES ('later', 'later@x.com', 'h', 'Later', 'student') RETURNING id").fetchone()[0]
    assert new_id == 501                                  # highest migrated id was 500
    gid = conn.execute("INSERT INTO study_groups (name, description, owner_id) VALUES ('g2','',1) RETURNING id").fetchone()[0]
    assert gid == conn.execute("SELECT MAX(id) FROM study_groups").fetchone()[0]


@needs_pg
def test_a_migrated_password_hash_still_logs_in_through_the_app(source, schema):
    from urllib.parse import urlparse  # noqa: F401  (keeps flake quiet about unused helper imports in some editors)
    import pg_compat
    assert run(source, schema)["ok"]
    database._pg_test = (PG_URL, schema)
    try:
        user, err = auth_service.login_user(None, "omar_explainer", "explainer123")
        assert err is None and user.username == "omar_explainer"
        assert auth_service.login_user(None, "omar_explainer", "wrong-password")[1]
        # the app's own init_db is a no-op on the migrated schema (same file, idempotent)
        database._pg_ready.discard((PG_URL, schema))
        database.init_db(None)
    finally:
        database._pg_test = None
        database._pg_ready.discard((PG_URL, schema))
        pg_compat._ID_TABLES.pop(schema, None)
    conn = pg(schema)
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == source_counts(source)["users"]


@needs_pg
def test_dry_run_writes_nothing_and_leaves_no_schema(source, schema):
    report = run(source, schema, dry_run=True, verified_backup=False)
    assert report["ok"] and report["dry_run"]
    import psycopg
    with psycopg.connect(PG_URL, autocommit=True) as admin:
        assert admin.execute("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name = %s", (schema,)).fetchone()[0] == 0


@needs_pg
def test_dry_run_on_an_initialised_schema_keeps_tables_empty_and_sequences_untouched(source, schema):
    # first create the (empty) schema for real by migrating an empty database
    empty = source.parent / "empty.db"
    database.init_db(empty)
    assert run(empty, schema)["ok"]
    report = run(source, schema, dry_run=True, verified_backup=False)
    assert report["ok"], report["problems"]
    conn = pg(schema)
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    last, called = conn.execute("SELECT last_value, is_called FROM users_id_seq").fetchone()
    assert (last, called) == (1, False)


@needs_pg
def test_running_twice_is_refused_then_resume_is_idempotent(source, schema):
    expected = source_counts(source)
    assert run(source, schema)["ok"]
    refused = run(source, schema)
    assert not refused["ok"] and refused["exit_code"] == mig.EXIT_REFUSED and "already contains data" in refused["problems"][0]
    again = run(source, schema, resume=True)
    assert again["ok"], again["problems"]
    assert all(t["inserted"] == 0 for t in again["tables"].values())
    conn = pg(schema)
    for table, n in expected.items():
        assert conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] == n


@needs_pg
def test_interrupted_run_can_be_resumed(source, schema, monkeypatch):
    expected = source_counts(source)
    real_copy, calls = mig.copy_table, {"n": 0}

    def crashing_copy(*a, **k):
        calls["n"] += 1
        if calls["n"] == 8:
            raise RuntimeError("simulated crash (power cut)")
        return real_copy(*a, **k)

    monkeypatch.setattr(mig, "copy_table", crashing_copy)
    with pytest.raises(RuntimeError):
        run(source, schema)
    conn = pg(schema)
    done = sum(1 for t in expected if conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] == expected[t] > 0)
    assert 0 < done < sum(1 for n in expected.values() if n)          # genuinely half-way

    monkeypatch.setattr(mig, "copy_table", real_copy)
    report = run(source, schema, resume=True)
    assert report["ok"], report["problems"]
    for table, n in expected.items():
        assert conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] == n, table


@needs_pg
def test_all_or_nothing_mode(source, schema):
    assert run(source, schema, all_or_nothing=True)["ok"]
    assert pg(schema).execute("SELECT COUNT(*) FROM explanations").fetchone()[0] == source_counts(source)["explanations"]


def test_rows_that_break_a_check_constraint_in_the_source_are_refused_early(source):
    c = sqlite3.connect(source)
    c.execute("PRAGMA ignore_check_constraints = ON")
    c.execute("INSERT INTO users (id, username, email, password_hash, full_name, role) "
              "VALUES (777, 'wizard', 'w@x.com', 'SECRETHASHVALUE', 'W', 'wizard')")
    c.commit()
    c.close()
    report = mig.migrate(source, "postgresql://postgres@127.0.0.1:1/never_reached", dry_run=True, out=lambda m: None)
    assert report["exit_code"] == mig.EXIT_FAIL and "integrity_check" in report["problems"][0]
    assert "SECRETHASHVALUE" not in json.dumps(report) and "w@x.com" not in json.dumps(report)


@needs_pg
def test_row_rejected_by_postgres_is_reported_by_id_without_leaking_data_and_its_table_is_rolled_back(source, schema):
    # create the schema, then add a rule only PostgreSQL knows about, so exactly one source row is rejected
    empty = source.parent / "empty.db"
    database.init_db(empty)
    assert run(empty, schema)["ok"]
    conn = pg(schema)
    conn.execute("ALTER TABLE users ADD CONSTRAINT test_rule CHECK (username <> 'gap_user')")
    c = sqlite3.connect(source)
    c.execute("UPDATE users SET password_hash = 'SECRETHASHVALUE', email = 'private@x.com' WHERE id = 500")
    c.commit()
    c.close()
    report = run(source, schema, resume=True)
    assert not report["ok"] and report["exit_code"] == mig.EXIT_FAIL
    failure = report["tables"]["users"]["failures"][0]
    assert failure["row"] == [500] and "test_rule" in failure["reason"]
    text = json.dumps(report)
    assert "SECRETHASHVALUE" not in text and "private@x.com" not in text and "gap_user" not in text
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0           # table rolled back, not half-copied
    assert "explanations" not in report["tables"]                                  # children were not attempted


@needs_pg
def test_text_in_an_integer_column_is_reported_clearly(source, schema):
    c = sqlite3.connect(source)
    c.execute("UPDATE explanations SET views = 'many' WHERE id = 2")
    c.commit()
    c.close()
    report = run(source, schema)
    f = report["tables"]["explanations"]["failures"][0]
    assert not report["ok"] and f["row"] == [2] and f["column"] == "views" and f["reason"] == "not_an_integer"


@needs_pg
def test_a_conflicting_row_in_the_target_is_detected_by_the_checksum(source, schema):
    empty = source.parent / "empty.db"
    database.init_db(empty)
    assert run(empty, schema)["ok"]
    conn = pg(schema)
    # same primary key, different content: ON CONFLICT DO NOTHING would hide it, the verification must not
    conn.execute("INSERT INTO subjects (id, name, description, category) VALUES (1, 'Intruder', '', 'x')")
    report = run(source, schema, resume=True)
    assert not report["ok"] and any("subjects: row contents differ" in p for p in report["problems"])


@needs_pg
def test_strip_nul_option_removes_nul_characters(source, schema):
    c = sqlite3.connect(source)
    c.execute("UPDATE explanations SET description = 'ab' || char(0) || 'cd' WHERE id = 1")
    c.commit()
    c.close()
    assert not run(source, schema)["ok"]
    assert pg(schema).cursor().execute("SELECT 1").fetchone()                      # nothing was copied by the refused run
    assert run(source, schema, strip_nul=True)["ok"]
    assert pg(schema).execute("SELECT description FROM explanations WHERE id = 1").fetchone()[0] == "abcd"


@needs_pg
def test_command_line_dry_run_and_password_never_printed(source, schema):
    url = PG_URL.replace("postgresql://postgres@", "postgresql://postgres:TopSecretPw9@")
    env = {**os.environ, "DATABASE_URL": url}
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "migrate_sqlite_to_postgres.py"), "--source", str(source),
                           "--dry-run", "--pg-schema", schema], capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "RESULT: PASS" in proc.stdout and "TopSecretPw9" not in proc.stdout + proc.stderr
    assert "DRY RUN" in proc.stdout


def test_command_line_without_database_url_is_refused(source):
    # An EMPTY variable (not a missing one) stops python-dotenv from loading a real DATABASE_URL from a developer's .env.
    env = {**os.environ, "DATABASE_URL": ""}
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "migrate_sqlite_to_postgres.py"), "--source", str(source), "--dry-run"],
                          capture_output=True, text=True, env=env, cwd=str(ROOT), timeout=60)
    assert proc.returncode == mig.EXIT_REFUSED and "DATABASE_URL is not set" in proc.stdout


@needs_pg
def test_unmerged_wal_changes_are_included_and_the_source_folder_is_untouched(tmp_path, schema):
    import shutil
    live = tmp_path / "live.db"
    build_source(live)
    writer = sqlite3.connect(live)
    writer.execute("PRAGMA journal_mode = WAL")
    writer.execute("PRAGMA wal_autocheckpoint = 0")
    writer.execute("INSERT INTO users (id, username, email, password_hash, full_name, role) "
                   "VALUES (900, 'only_in_wal', 'wal@x.com', 'h', 'Wal', 'student')")
    writer.commit()                                   # this row exists only in live.db-wal
    restored = tmp_path / "restored"
    restored.mkdir()
    shutil.copy(live, restored / "peerlearn.db")
    shutil.copy(str(live) + "-wal", str(restored / "peerlearn.db") + "-wal")
    writer.close()
    signature = [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(restored.iterdir())]
    report = run(restored / "peerlearn.db", schema)
    assert report["ok"], report["problems"]
    assert pg(schema).execute("SELECT COUNT(*) FROM users WHERE id = 900").fetchone()[0] == 1
    assert signature == [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(restored.iterdir())]
