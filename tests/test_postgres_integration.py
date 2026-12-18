"""Integration tests that need a REAL PostgreSQL server.

Run them with a throwaway local server:
    PEERLEARN_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:5432/peerlearn_test pytest tests/test_postgres_integration.py
Without that variable every test here is reported as SKIPPED ("BLOCKED: no PostgreSQL configured"). They are never
run against Supabase (conftest refuses non-local hosts).
"""
import os
import sqlite3
import tempfile
import uuid
from pathlib import Path

import pytest

import database
import pg_compat

PG_URL = os.environ.get("PEERLEARN_TEST_DATABASE_URL", "").strip()
pytestmark = pytest.mark.skipif(not PG_URL, reason="BLOCKED: no PostgreSQL configured (PEERLEARN_TEST_DATABASE_URL)")

SQLITE_TO_PG = {"INTEGER": {"integer"}, "TEXT": {"text", "citext"}, "REAL": {"double precision"}}


def _tables(conn):
    return {r["table_name"] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()").fetchall()}


def test_connects_and_pooler_settings(tmp_db):
    conn = pg_compat.connect(PG_URL)                       # the pooled production code path (public schema)
    try:
        assert conn.execute("SELECT 1 AS one").fetchone()["one"] == 1
        assert conn._raw.prepare_threshold is None         # transaction-pooler safe
    finally:
        conn.close()


def test_schema_has_29_tables_and_is_idempotent(tmp_db):
    conn = database.get_connection(tmp_db)
    try:
        sql = database.POSTGRES_SCHEMA_FILE.read_text(encoding="utf-8")
        for _ in range(2):                                 # running it again on an existing database must be harmless
            conn.run_script(sql)
            conn.commit()
        assert len(_tables(conn)) == 29
        assert conn.execute("SELECT COUNT(*) AS n FROM subjects").fetchone()["n"] == 0   # schema creates no seed data
    finally:
        conn.close()


def test_schema_matches_sqlite_schema(tmp_db):
    """Every table/column of the SQLite schema exists in PostgreSQL with a compatible type and nullability."""
    saved, database._pg_test = database._pg_test, None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            lite = Path(tmp) / "parity.db"
            database.init_db(lite)
            import curriculum
            curriculum.sync_curriculum(lite)
            sq = sqlite3.connect(str(lite))
            sq_tables = [r[0] for r in sq.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            sq_cols = {t: sq.execute(f"PRAGMA table_info({t})").fetchall() for t in sq_tables}
            sq_idx = {r[0] for r in sq.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL")}
            sq.close()
    finally:
        database._pg_test = saved
    conn = database.get_connection(tmp_db)
    try:
        assert set(sq_tables) == _tables(conn)
        for table, cols in sq_cols.items():
            pg = {r["column_name"]: r for r in conn.execute(
                "SELECT column_name, data_type, udt_name, is_nullable FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = ?", (table,)).fetchall()}
            assert {c[1] for c in cols} == set(pg), f"column mismatch in {table}"
            for _cid, name, ctype, notnull, _default, pk in cols:
                kind = {r for r in (pg[name]["data_type"], pg[name]["udt_name"])}
                assert kind & SQLITE_TO_PG[ctype.upper()], f"{table}.{name}: {ctype} vs {kind}"
                if notnull or pk:
                    assert pg[name]["is_nullable"] == "NO", f"{table}.{name} should be NOT NULL"
        pg_idx = {r["indexname"] for r in conn.execute(
            "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()").fetchall()}
        assert sq_idx <= pg_idx
        fks = conn.execute("SELECT COUNT(*) AS n FROM information_schema.table_constraints "
                           "WHERE table_schema = current_schema() AND constraint_type = 'FOREIGN KEY'").fetchone()["n"]
        assert fks >= 30
    finally:
        conn.close()


def test_row_level_security_enabled_everywhere(tmp_db):
    conn = database.get_connection(tmp_db)
    try:
        off = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = current_schema() "
                           "AND NOT rowsecurity").fetchall()
        assert off == [], f"RLS disabled on: {[r[0] for r in off]}"
    finally:
        conn.close()


def test_lastrowid_insert_or_ignore_and_row_access(tmp_db):
    conn = database.get_connection(tmp_db)
    try:
        a = conn.execute("INSERT INTO subjects (name, description, category) VALUES (?, ?, ?)", ("Physics", "", "Sci"))
        b = conn.execute("INSERT INTO subjects (name, description, category) VALUES (?, ?, ?)", ("Maths", "", "Sci"))
        assert isinstance(a.lastrowid, int) and b.lastrowid == a.lastrowid + 1
        dup = conn.execute("INSERT OR IGNORE INTO subjects (name, description, category) VALUES (?, ?, ?)",
                           ("physics", "", "Sci"))          # same name, different case: citext unique -> ignored
        assert dup.rowcount == 0 and dup.lastrowid is None
        row = conn.execute("SELECT id, name FROM subjects WHERE name = ?", ("PHYSICS",)).fetchone()
        assert row["name"] == "Physics" and row[0] == a.lastrowid and dict(row)["id"] == a.lastrowid
    finally:
        conn.close()


def test_case_insensitive_username_email_and_search(seeded_db):
    from services import auth_service, explanation_service
    user, err = auth_service.register_user(seeded_db, "CaseUser", "Case@Example.com", "Passw0rd!x", "Case User", "student")
    assert user is not None, err
    dup, _ = auth_service.register_user(seeded_db, "caseuser", "other@example.com", "Passw0rd!x", "Dup", "student")
    assert dup is None                                      # NOCASE uniqueness preserved (citext)
    again, _ = auth_service.register_user(seeded_db, "another", "CASE@example.COM", "Passw0rd!x", "Dup", "student")
    assert again is None                                    # same e-mail, different case
    logged_in, _ = auth_service.login_user(seeded_db, "CASE@example.COM", "Passw0rd!x")
    assert logged_in is not None and logged_in.username == "CaseUser"
    wrong, _ = auth_service.login_user(seeded_db, "caseuser", "wrong-password")
    assert wrong is None
    # LIKE search is case-insensitive like SQLite, and wildcards typed by the user are matched literally
    assert explanation_service.list_explanations(seeded_db, search="ZZZ-no-such-thing-ZZZ") == []
    assert explanation_service.list_explanations(seeded_db, search="%") == []


def test_numeric_results_look_like_sqlite(seeded_db):
    conn = database.get_connection(seeded_db)
    try:
        r = conn.execute("SELECT COUNT(*) AS c, SUM(views) AS s, AVG(views) AS a FROM explanations").fetchone()
        assert isinstance(r["c"], int) and isinstance(r["s"] or 0, (int, float)) and isinstance(r["a"] or 0.0, (int, float))
        assert not hasattr(r["a"], "quantize")             # never a decimal.Decimal
    finally:
        conn.close()


def test_foreign_key_violation_raises_and_connection_stays_usable(tmp_db):
    conn = database.get_connection(tmp_db)
    try:
        with pytest.raises(pg_compat.IntegrityError):
            conn.execute("INSERT INTO explanations (subject_id, author_id, title, content) VALUES (?, ?, ?, ?)",
                         (999, 999, "t", "c"))
        conn.rollback()
        assert conn.execute("SELECT COUNT(*) AS n FROM explanations").fetchone()["n"] == 0
    finally:
        conn.close()


def test_sqlite_only_sql_is_rejected_by_wrapper(tmp_db):
    conn = database.get_connection(tmp_db)
    try:
        with pytest.raises(pg_compat.UnsupportedSQL):
            conn.execute("PRAGMA table_info(users)")
    finally:
        conn.close()


def test_timestamps_have_sqlite_text_format(seeded_db):
    conn = database.get_connection(seeded_db)
    try:
        ts = conn.execute("SELECT created_at FROM users LIMIT 1").fetchone()["created_at"]
        assert isinstance(ts, str) and len(ts) == 19 and ts[4] == "-" and ts[10] == " "
        later = conn.execute("SELECT pl_now_plus('+30 minutes') AS t, pl_now() AS n").fetchone()
        assert later["t"] > later["n"]
    finally:
        conn.close()


# ------------------------------------------------------------------ pooling, concurrency, secrets, privileges
def _scratch_table(conn):
    name = "pl_scratch_" + uuid.uuid4().hex[:8]
    conn._raw.execute(f"CREATE TABLE {name} (id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY, v TEXT)")
    conn.commit()
    return name


def test_pool_does_not_leak_connections(tmp_db):
    pool = pg_compat.get_pool(PG_URL, 5)
    for _ in range(40):
        conn = pg_compat.connect(PG_URL)
        conn.execute("SELECT 1").fetchone()               # read-only: leaves a transaction open until close()
        conn.close()
        conn.close()                                       # closing twice must be harmless
    stats = pool.get_stats()
    assert stats["pool_available"] == stats["pool_size"] and stats.get("requests_waiting", 0) == 0


def test_concurrent_threads_share_the_pool(tmp_db):
    import threading
    setup = pg_compat.connect(PG_URL)
    table = _scratch_table(setup)
    setup.close()
    errors, ids = [], []

    def work(n):
        try:
            for i in range(10):
                c = pg_compat.connect(PG_URL)
                ids.append(c.execute(f"INSERT INTO {table} (v) VALUES (?)", (f"{n}-{i}",)).lastrowid)
                c.commit()
                c.close()
        except Exception as exc:                          # pragma: no cover
            errors.append(repr(exc))

    threads = [threading.Thread(target=work, args=(n,)) for n in range(20)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    cleanup = pg_compat.connect(PG_URL)
    try:
        assert errors == [] and len(ids) == 200 and len(set(ids)) == 200     # every insert got its own id
        assert cleanup.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 200
    finally:
        cleanup._raw.execute(f"DROP TABLE {table}")
        cleanup.commit()
        cleanup.close()


def test_connection_errors_do_not_leak_the_password():
    secret = "S3cr3t-Passw0rd-Do-Not-Leak"
    bad = f"postgresql://postgres.abc:{secret}@127.0.0.1:1/postgres?connect_timeout=2"
    with pytest.raises(pg_compat.DatabaseUnavailable) as err:
        pg_compat.connect(bad)
    assert secret not in str(err.value) and "127.0.0.1" not in str(err.value)
    assert err.value.__cause__ is None and err.value.__suppress_context__      # no chained driver error either
    assert secret not in pg_compat.redact(f"could not connect using {bad}", bad)


def test_api_roles_have_no_access(tmp_db):
    """Supabase's `anon` / `authenticated` roles must not be able to read or write any table (RLS + REVOKE)."""
    import psycopg
    admin = psycopg.connect(PG_URL, autocommit=True)
    try:
        if not admin.execute("SELECT rolsuper FROM pg_roles WHERE rolname = current_user").fetchone()[0]:
            pytest.skip("needs a superuser on the throwaway server")
        for role in ("anon", "authenticated"):
            admin.execute(f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') "
                          f"THEN CREATE ROLE {role} NOLOGIN; END IF; END $$")
        schema = database._pg_test[1]
        admin.execute(f'GRANT USAGE ON SCHEMA "{schema}" TO anon, authenticated')
        admin.execute(f'GRANT ALL ON ALL TABLES IN SCHEMA "{schema}" TO anon, authenticated')   # what Supabase does by default
        database._pg_ready.discard(database._pg_test)                                           # re-run the schema (revokes)
        database.init_db(tmp_db)
        for role in ("anon", "authenticated"):
            for table in ("users", "explanations", "group_messages"):
                for priv in ("SELECT", "INSERT", "UPDATE", "DELETE"):
                    assert not admin.execute(f"SELECT has_table_privilege('{role}', '\"{schema}\".{table}', '{priv}')").fetchone()[0], \
                        f"{role} can {priv} {table}"
            admin.execute(f"SET ROLE {role}")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                admin.execute(f'SELECT * FROM "{schema}".users')
            admin.execute("RESET ROLE")
    finally:
        admin.close()
