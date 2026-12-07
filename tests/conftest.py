from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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


@pytest.fixture
def client_factory(
    conn: sqlite3.Connection, db_path: Path
) -> Iterator[Callable[..., TestClient]]:
    """Builds a `TestClient` against the app in `api.py`, wired to a
    caller-supplied `today` (dependency injection is exactly what makes
    this possible with no monkeypatching of the real wall clock — see
    `api_routes/deps.py`).

    ⚠️ Deliberately does **not** hand the test's own `conn` object
    straight to `dependency_overrides[get_conn]`: `TestClient` runs the
    ASGI app through anyio's worker-thread pool, and a bare
    `sqlite3.Connection` (this project's `conn` fixture included) is
    usable only from the thread that created it. The override below
    opens a second, `check_same_thread=False` connection to the exact
    same on-disk `db_path` instead — SQLite's WAL mode makes every write
    this test commits through `conn` immediately visible to it, so the
    two connections behave as one database throughout the test."""
    from api import app as fastapi_app
    from api_routes.deps import get_conn, get_today

    def _override_get_conn() -> Iterator[sqlite3.Connection]:
        test_conn = sqlite3.connect(db_path, check_same_thread=False)
        test_conn.row_factory = sqlite3.Row
        test_conn.execute("PRAGMA journal_mode = WAL")
        test_conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield test_conn
        finally:
            test_conn.close()

    def _make(today: date | None = None) -> TestClient:
        fastapi_app.dependency_overrides[get_conn] = _override_get_conn
        if today is not None:
            fastapi_app.dependency_overrides[get_today] = lambda: today
        else:
            # No override: falls through to the real `get_today`, which
            # is the one legitimate real-wall-clock call site in the
            # whole codebase (see `api_routes/deps.py`).
            fastapi_app.dependency_overrides.pop(get_today, None)
        return TestClient(fastapi_app)

    yield _make
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def no_calibration_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ticket 139: an exercise's first two weeks settle a weight instead of
    jumping. A test about the double-progression rule itself (or what is built
    on it) runs past that window, so its first Session is jump-eligible.
    `tests/test_139_calibration.py` is the only file that runs inside it."""
    from core.training import calibration

    monkeypatch.setattr(calibration, "CALIBRATION_DAYS", 0)
