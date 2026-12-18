"""Deployment-readiness checks: repository hygiene, Streamlit Cloud config, dependencies, secrets, startup."""
import ast
import os
import re
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "app.py")
# import name -> distribution name in requirements.txt
DIST = {"PIL": "pillow", "dotenv": "python-dotenv", "psycopg_pool": "psycopg", "fitz": "pymupdf"}
SKIP_DIRS = {"__pycache__", ".venv", "venv", "data", "backups", ".git"}


def _requirements(name="requirements.txt"):
    out = {}
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line and not line.startswith("-"):
            m = re.match(r"([A-Za-z0-9_.-]+)(\[[^\]]*\])?(.*)", line)
            out[m.group(1).lower()] = m.group(3).strip()
    return out


def _project_files(*suffixes):
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in suffixes and not (set(path.relative_to(ROOT).parts) & SKIP_DIRS):
            yield path


# ---- dependencies --------------------------------------------------------------------------------------------
def test_every_third_party_import_is_in_requirements():
    local = {p.stem for p in ROOT.glob("*.py")} | {p.name for p in ROOT.iterdir() if p.is_dir()}
    dev_only = {"pytest"}
    needed = set()
    for path in _project_files(".py"):
        if "tests" in path.relative_to(ROOT).parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module.split(".")[0]]
            for n in names:
                if n not in sys.stdlib_module_names and n not in local and n not in dev_only:
                    needed.add(DIST.get(n, n).lower())
    missing = needed - set(_requirements())
    assert not missing, f"imported but not in requirements.txt: {sorted(missing)}"


def test_every_runtime_requirement_has_an_upper_bound():
    open_ended = [n for n, spec in _requirements().items() if "<" not in spec]
    assert not open_ended, f"add an upper bound (a surprise major release can break the deploy): {open_ended}"


def test_dev_requirements_include_runtime_ones():
    text = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "-r requirements.txt" in text and "pytest" in text


# ---- Streamlit configuration ---------------------------------------------------------------------------------
def test_streamlit_config_is_in_the_folder_streamlit_reads():
    path = ROOT / ".streamlit" / "config.toml"
    assert path.is_file(), "config.toml must live in .streamlit/ (a copy at the repo root is ignored)"
    assert not (ROOT / "config.toml").exists(), "a root-level config.toml is ignored by Streamlit; remove it"
    config = tomllib.loads(path.read_text(encoding="utf-8"))
    assert config["server"]["maxUploadSize"] >= 25          # group uploads allow 25 MB per file
    assert config["client"]["showErrorDetails"] == "none"    # visitors never see stack traces
    assert config["browser"]["gatherUsageStats"] is False


def test_entry_point_exists_at_repo_root():
    assert (ROOT / "app.py").is_file()
    compile(Path(APP).read_text(encoding="utf-8"), APP, "exec")


# ---- repository hygiene and secrets --------------------------------------------------------------------------
def test_gitignore_blocks_secrets_data_and_caches():
    rules = set((ROOT / ".gitignore").read_text(encoding="utf-8").split())
    for needed in (".env", "data/", "__pycache__/", "*.db", "secrets.toml", ".streamlit/secrets.toml", "HANDOVER_*.md"):
        assert needed in rules, f".gitignore is missing {needed}"
    assert "!.env.example" in rules


SECRET_PATTERNS = {
    "Groq key": r"gsk_[A-Za-z0-9]{20,}",
    "Google key": r"AIza[0-9A-Za-z_\-]{30,}",
    "OpenAI/other sk- key": r"\bsk-[A-Za-z0-9]{20,}",
    "xAI key": r"xai-[A-Za-z0-9]{20,}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "database URL with a real-looking password": r"postgres(?:ql)?://[^\s:@/]+:(?!<|pw\b|password\b|YOUR|\.\.\.)[^\s@<>]{6,}@",
}


def test_no_secrets_in_tracked_text_files():
    hits = []
    for path in _project_files(".py", ".md", ".toml", ".txt", ".sql", ".sh", ".ps1", ".example"):
        text = path.read_text(encoding="utf-8", errors="ignore")
        in_tests = "tests" in path.relative_to(ROOT).parts      # tests use obviously fake URLs such as ...:pw@host
        for label, pattern in SECRET_PATTERNS.items():
            if in_tests and label.startswith("database URL"):
                continue
            if re.search(pattern, text):
                hits.append(f"{path.relative_to(ROOT)}: {label}")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    for label, pattern in SECRET_PATTERNS.items():
        if re.search(pattern, env_example):
            hits.append(f".env.example: {label}")
    assert not hits, hits


def test_example_env_has_no_filled_in_secret_values():
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.lstrip().startswith("#") and re.search(r"KEY|PASSWORD|SECRET|DATABASE_URL", key):
            assert value.strip() == "", f".env.example must not ship a value for {key}"


def test_demo_seed_is_off_by_default_in_the_example_env():
    assert re.search(r"^PEERLEARN_SEED_DEMO=false\s*$", (ROOT / ".env.example").read_text(encoding="utf-8"), re.M)


# ---- startup and secrets (drive the real app.py) -------------------------------------------------------------
@pytest.mark.sqlite_only
def test_streamlit_secrets_become_env_vars_without_overriding_real_ones(tmp_db, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("QA_SECRET_ENV_WINS", "from-environment")
    for name in ("QA_SECRET_SCALAR", "QA_SECRET_TABLE"):
        monkeypatch.delenv(name, raising=False)
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["QA_SECRET_SCALAR"] = "value-1"
    at.secrets["QA_SECRET_ENV_WINS"] = "from-secrets"
    at.secrets["QA_SECRET_TABLE"] = {"nested": "ignored"}      # TOML tables are not exported
    at.run()
    assert not at.exception
    try:
        assert os.environ.get("QA_SECRET_SCALAR") == "value-1"
        assert os.environ.get("QA_SECRET_ENV_WINS") == "from-environment"
        assert "QA_SECRET_TABLE" not in os.environ
    finally:
        os.environ.pop("QA_SECRET_SCALAR", None)


@pytest.mark.sqlite_only
def test_unreachable_database_shows_a_friendly_message_not_a_crash(tmp_db, monkeypatch):
    from streamlit.testing.v1 import AppTest

    import database
    from pg_compat import DatabaseUnavailable

    def _down(*args, **kwargs):
        raise DatabaseUnavailable("Could not connect to the database. (test)")

    monkeypatch.setattr(database, "init_db", _down)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, "the visitor must not get Streamlit's crash page"
    assert any("cannot reach its database" in str(e.value) for e in at.error)
    assert not at.sidebar.radio, "nothing else should render when the database is down"


@pytest.mark.sqlite_only
def test_app_starts_logged_out_on_the_landing_page(tmp_db):
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception and at.session_state["user"] is None


# ---- deleting a group needs an explicit confirmation ---------------------------------------------------------
@pytest.mark.sqlite_only
def test_group_cannot_be_deleted_without_ticking_the_confirmation(seeded_db):
    from streamlit.testing.v1 import AppTest

    from services import auth_service, group_service

    conn = __import__("database").get_connection(seeded_db)
    owner_id = conn.execute("SELECT id FROM users WHERE username = 'sara_student'").fetchone()["id"]
    conn.close()
    group, error = group_service.create_group(seeded_db, "Delete me", "", None, owner_id)
    assert error is None
    gid = group["id"]

    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["user"] = auth_service.user_to_session(auth_service.get_user_by_id(None, owner_id))
    at.session_state["nav_page"] = "Study Groups"
    at.session_state["open_group"] = gid
    at.run()
    assert not at.exception
    delete = next(b for b in at.button if b.key == f"del_{gid}")
    assert delete.disabled, "Delete group must stay disabled until the checkbox is ticked"
    assert group_service.get_group(None, gid) is not None

    next(c for c in at.checkbox if c.key == f"del_sure_{gid}").check()
    at.run()
    next(b for b in at.button if b.key == f"del_{gid}").click()
    at.run()
    assert not at.exception
    assert group_service.get_group(None, gid) is None
