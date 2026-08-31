"""The app's lifespan handler runs migrations exactly once at process
startup (ticket 27's phase-6 fix), never per-request -- see
`api_routes/deps.py::get_conn`'s docstring for why per-request migration
checks were needless I/O and widened the window for lock contention
between concurrent requests' own setup work."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from api import app
from api_routes.deps import DB_PATH_ENV_VAR


def test_lifespan_migrates_the_real_db_path_on_startup(
    tmp_path: Path, monkeypatch
) -> None:
    """Entering the app as a context manager (the real production path
    -- `uvicorn api:app` triggers the same lifespan protocol) must
    migrate a brand-new file at `LVTM_DB_PATH`, with no request needed
    to trigger it."""
    real_db_path = tmp_path / "lifeview.db"
    monkeypatch.setenv(DB_PATH_ENV_VAR, str(real_db_path))
    assert not real_db_path.exists()

    with TestClient(app):
        pass  # lifespan startup/shutdown both fire around this block

    assert real_db_path.exists()
    conn = sqlite3.connect(real_db_path)
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    }
    conn.close()
    assert "area" in tables  # migration 0001 applied
    assert "habit" in tables  # migration 0003 applied
    assert "view" in tables  # migration 0009 (this phase) applied
