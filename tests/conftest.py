from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from core.db import connect, run_migrations


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "lifeview-test.db"


@pytest.fixture
def conn(db_path: Path) -> sqlite3.Connection:
    """A migrated, temp-file SQLite connection — a fresh database per test."""
    connection = connect(db_path)
    run_migrations(connection)
    try:
        yield connection
    finally:
        connection.close()
