"""Shared pytest fixtures.

Default: every test uses a fresh temporary SQLite database.

PostgreSQL mode (opt-in): set PEERLEARN_TEST_DATABASE_URL to a THROWAWAY PostgreSQL server and the very same
tests run against it. Each test gets its own schema (t_<random>) that is dropped afterwards. Safety rails:
  * only local hosts are accepted unless PEERLEARN_TEST_ALLOW_REMOTE=1 (so Supabase cannot be hit by accident),
  * the app's real DATABASE_URL is ignored during tests (see database.database_url()),
  * only the generated t_* schema is ever dropped.
Tests marked `sqlite_only` (SQLite backup/restore tooling) are skipped in PostgreSQL mode.
"""
import os
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlparse

import pytest

import database
from database import init_db, seed_demo_data

PG_URL = os.environ.get("PEERLEARN_TEST_DATABASE_URL", "").strip()


def _check_pg_url_is_safe(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in ("localhost", "127.0.0.1", "::1") and os.environ.get("PEERLEARN_TEST_ALLOW_REMOTE") != "1":
        raise RuntimeError(
            f"PEERLEARN_TEST_DATABASE_URL points at {host!r}. Tests create and drop schemas, so only a local "
            "throwaway PostgreSQL is accepted (set PEERLEARN_TEST_ALLOW_REMOTE=1 only for a disposable database).")


if PG_URL:
    _check_pg_url_is_safe(PG_URL)


def pytest_configure(config):
    config.addinivalue_line("markers", "real_env_loader: test exercises ai_service._load_env_file itself (keeps the real loader)")
    config.addinivalue_line("markers", "sqlite_only: test exercises SQLite-specific tooling; skipped in PostgreSQL mode")


def pytest_collection_modifyitems(config, items):
    if PG_URL:
        skip = pytest.mark.skip(reason="SQLite-only test (PostgreSQL mode)")
        for item in items:
            if "sqlite_only" in item.keywords:
                item.add_marker(skip)


@pytest.fixture
def tmp_db():
    """A fresh, empty database wired into the app for the duration of one test.

    Returns a Path. SQLite mode: the database file itself. PostgreSQL mode: a path in a temp folder (services only
    use its parent for uploaded files; every query goes to the test's private PostgreSQL schema).
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        old_path = database.DB_PATH
        database.DB_PATH = db_path
        if not PG_URL:
            init_db(db_path)
            try:
                yield db_path
            finally:
                database.DB_PATH = old_path
            return

        import psycopg
        import pg_compat
        schema = "t_" + uuid.uuid4().hex[:12]
        admin = psycopg.connect(PG_URL, autocommit=True)
        admin.execute(f'CREATE SCHEMA "{schema}"')
        database._pg_test = (PG_URL, schema)
        try:
            init_db(db_path)
            yield db_path
        finally:
            database._pg_test = None
            database._pg_ready.discard((PG_URL, schema))
            pg_compat._ID_TABLES.pop(schema, None)
            import curriculum
            curriculum._pg_synced.discard((PG_URL, schema))
            admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            admin.close()
            database.DB_PATH = old_path


@pytest.fixture
def seeded_db(tmp_db):
    """A temporary database pre-filled with demo users and subjects."""
    seed_demo_data(tmp_db)
    return tmp_db


@pytest.fixture(autouse=True)
def _isolate_ai_environment(request, monkeypatch):
    """Every test starts with NO AI provider configured, whatever is on the developer's machine.

    Without this, tests that expect the offline fallback fail on a PC that has a real key in .env (ai_service re-reads
    .env on every call, which even undoes monkeypatch.delenv) or Ollama running on localhost:11434 (auto mode probes it).
    Tests that need a provider set their own variables with monkeypatch afterwards, exactly as before.
    """
    from services import ai_service
    names = {"AI_API_KEY"} | {cfg["key_env"] for cfg in ai_service.PROVIDER_PRESETS.values() if cfg.get("key_env")}
    for name in list(os.environ):
        if name.startswith(("AI_", "OLLAMA_")) or name in names:
            monkeypatch.delenv(name, raising=False)
    if not request.node.get_closest_marker("real_env_loader"):      # tests of the .env parser itself keep the real loader
        monkeypatch.setattr(ai_service, "_load_env_file", lambda: None)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")      # nothing listens on port 9: no local Ollama is found
    ai_service._probe_cache.clear()
