"""Streamlit startup/deployment behaviour: Secrets handling, database-down screen, PostgreSQL latch.

Each scenario runs the real app.py in a separate process (so DATABASE_URL, which is deliberately ignored inside pytest,
is honoured). The only database URL ever used points at a closed port on 127.0.0.1: nothing leaves this machine, and
DATABASE_URL is always pinned explicitly so a developer's real .env can never be picked up by these tests.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

RUNNER = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from streamlit.testing.v1 import AppTest
at = AppTest.from_file(sys.argv[1] + "/app.py", default_timeout=120).run()
print("RESULT=" + json.dumps({
    "exceptions": [str(e.value)[:200] for e in at.exception],
    "errors": [e.value for e in at.error],
    "infos": [i.value for i in at.info],
    "buttons": [b.label for b in at.button],
    "sidebar_radios": [r.key for r in at.radio],
}))
'''

CLOSED_PORT_URL = "postgresql://nobody:not-a-real-password@127.0.0.1:9/postgres"


def run_app(tmp_path, secrets_toml=None, **env):
    home = tmp_path / "home"
    (home / ".streamlit").mkdir(parents=True)
    if secrets_toml is not None:
        (home / ".streamlit" / "secrets.toml").write_text(secrets_toml, encoding="utf-8")
    environment = {k: v for k, v in os.environ.items()
                   if k not in ("PYTEST_CURRENT_TEST", "PEERLEARN_TEST_DATABASE_URL", "DATABASE_URL", "PEERLEARN_REQUIRE_POSTGRES",
                                "PEERLEARN_SEED_DEMO", "PEERLEARN_ADMIN_PASSWORD")}
    environment.update({"HOME": str(home), "USERPROFILE": str(home), "PEERLEARN_DB_PATH": str(tmp_path / "app.db"),
                        "AI_PROVIDER": "none", "PYTHONPATH": str(ROOT)})
    environment.update(env)
    url = environment.get("DATABASE_URL", "")
    assert url in ("", CLOSED_PORT_URL), "tests must never be pointed at a real database"
    out = subprocess.run([sys.executable, "-c", RUNNER, str(ROOT)], capture_output=True, text=True, env=environment,
                         cwd=str(tmp_path), timeout=240)
    lines = [l for l in out.stdout.splitlines() if l.startswith("RESULT=")]
    assert lines, out.stderr[-1500:]
    return json.loads(lines[-1][len("RESULT="):])


def test_unreadable_secrets_stop_the_app_instead_of_falling_back_to_sqlite(tmp_path):
    # DATABASE_URL without quotes is invalid TOML: the old code swallowed the error and ran on the temporary SQLite file
    result = run_app(tmp_path, 'DATABASE_URL = postgresql://u:p@host:6543/postgres\n', DATABASE_URL="")
    assert result["exceptions"] == []
    assert "The app settings (Secrets) could not be read." in result["errors"]
    assert not (tmp_path / "app.db").exists()                       # it never even created the fallback database


def test_database_url_nested_under_a_table_is_still_used(tmp_path):
    secrets = f'[connections]\nDATABASE_URL = "{CLOSED_PORT_URL}"\n'
    result = run_app(tmp_path, secrets)
    # it tried PostgreSQL (closed port) and showed the friendly screen, instead of silently using SQLite
    assert result["errors"] == ["PeerLearn cannot reach its database right now."]
    assert result["buttons"] == ["Try again"]
    assert not (tmp_path / "app.db").exists()


def test_database_down_shows_a_friendly_screen_without_leaking_details(tmp_path):
    result = run_app(tmp_path, DATABASE_URL=CLOSED_PORT_URL)
    assert result["exceptions"] == []
    assert result["errors"] == ["PeerLearn cannot reach its database right now."]
    shown = json.dumps(result)
    for leak in ("nobody", "not-a-real-password", "127.0.0.1", "psycopg", "Traceback"):
        assert leak not in shown


def test_require_postgres_latch_refuses_to_run_on_the_temporary_sqlite_file(tmp_path):
    result = run_app(tmp_path, PEERLEARN_REQUIRE_POSTGRES="true", DATABASE_URL="")
    assert result["exceptions"] == [] and result["errors"] == ["PeerLearn cannot reach its database right now."]
    assert any("require PostgreSQL" in i for i in result["infos"])
    assert not (tmp_path / "app.db").exists()


def test_normal_local_start_still_works_and_shows_the_landing_page(tmp_path):
    result = run_app(tmp_path, DATABASE_URL="")
    assert result["exceptions"] == [] and result["errors"] == []
    assert any("Start your journey" in b for b in result["buttons"])


def test_secrets_that_are_fine_do_not_stop_the_app(tmp_path):
    result = run_app(tmp_path, 'SMTP_HOST = "smtp.gmail.com"\nSMTP_PORT = 587\n', DATABASE_URL="")
    assert result["exceptions"] == [] and result["errors"] == []
