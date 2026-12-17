"""Shared pytest fixtures. Every test uses a temporary SQLite database."""
import tempfile
from pathlib import Path

import pytest

import database
from database import init_db, seed_demo_data


@pytest.fixture
def tmp_db():
    """A fresh temporary database path, wired into database.DB_PATH for the test."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        old_path = database.DB_PATH
        database.DB_PATH = db_path
        init_db(db_path)
        yield db_path
        database.DB_PATH = old_path


@pytest.fixture
def seeded_db(tmp_db):
    """A temporary database pre-filled with demo users and subjects."""
    seed_demo_data(tmp_db)
    return tmp_db
