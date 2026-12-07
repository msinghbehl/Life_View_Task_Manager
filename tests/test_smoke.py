"""`scripts/smoke.py`: the read-only check `deploy.sh ship` runs after a restart
(ticket 156 D2).

Run here against a TestClient over a seeded temp database and, once, against a
real uvicorn on an ephemeral port with its own temp database. Never against the
live app. The one thing the smoke must never do is write, so the seeded runs
compare the database file byte for byte before and after.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.db import connect, run_migrations
from core.habits import ScheduleKind, create_habit
from core.training.exercises_import import import_exercises
from core.training.program_seed import seed_full_body_program
from scripts import smoke

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://testserver"
needs_dist = pytest.mark.skipif(
    not (ROOT / "web" / "dist" / "index.html").is_file(),
    reason="web/dist not built -- the SPA routes the smoke checks aren't served",
)


@pytest.fixture
def seeded(conn: sqlite3.Connection, db_path: Path) -> Path:
    import_exercises(conn, json.loads((ROOT / "data" / "exercises.json").read_text()))
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    create_habit(conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3)
    seed_full_body_program(conn, today=date(2026, 1, 1))
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return db_path


class Recorder:
    """A smoke `fetch` over a TestClient that remembers every call."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method: str, url: str, accept: str) -> tuple[int, str]:
        self.calls.append((method, url.removeprefix(BASE)))
        try:
            r = self.client.request(method, url.removeprefix(BASE), headers={"Accept": accept})
        except Exception as exc:  # a route that raises is a 500 to a real client
            return 500, repr(exc)
        return r.status_code, r.text


@pytest.fixture
def fetch(client_factory: Callable[..., TestClient], seeded: Path) -> Recorder:
    return Recorder(client_factory())


def _run(fetch: Callable[[str, str, str], tuple[int, str]]) -> tuple[int, list[str]]:
    lines: list[str] = []
    return smoke.run(BASE, fetch, lines.append), lines


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@needs_dist
def test_passes_against_a_seeded_app_and_prints_one_line_per_url(fetch: Recorder) -> None:
    status, lines = _run(fetch)
    assert status == 0, lines
    assert len(lines) == len(fetch.calls) >= 9
    assert all(line.startswith("ok") for line in lines), lines
    assert any("/programs/1/next" in line for line in lines)
    assert any("/sessions/today?program_id=1" in line for line in lines)
    assert [path for _, path in fetch.calls][-2:] == ["/", "/train"]


def test_issues_only_gets(fetch: Recorder) -> None:
    _run(fetch)
    assert fetch.calls, "the smoke made no request at all"
    assert {method for method, _ in fetch.calls} == {"GET"}


def test_a_route_that_500s_fails_naming_its_url_and_stops(
    fetch: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: object, **_k: object) -> bool:
        raise RuntimeError("the Program read is broken")

    monkeypatch.setattr("api_routes.training_slots.program_has_open_session", boom)
    status, lines = _run(fetch)
    assert status != 0
    assert lines[-1].startswith("FAIL") and "500" in lines[-1] and "/programs/1/next" in lines[-1], lines
    assert not any("/sessions/today" in line for line in lines), "the smoke must stop at the first failure"


def _canned(overrides: dict[str, tuple[int, str]]) -> Callable[[str, str, str], tuple[int, str]]:
    good: dict[str, tuple[int, str]] = {
        "/widgets/remaining-gauge": (200, '{"items": []}'),
        "/widgets/filtered-list": (200, '{"items": []}'),
        "/widgets/streak-panel": (200, '{"items": []}'),
        "/economy/growth": (200, '{"since": "2026-11-01", "growth_xp": 0}'),
        "/widgets/heatmap": (200, '{"items": []}'),
        "/programs/1/next": (200, '{"cards": [], "session_open": false}'),
        "/programs": (200, '[{"id": 1}]'),
        "/sessions/today": (200, '{"status": "preview"}'),
        "/train": (200, "<!doctype html><html></html>"),
        "/": (200, "<!DOCTYPE html><html></html>"),
    }
    table = {**good, **overrides}

    def fetch(_method: str, url: str, _accept: str) -> tuple[int, str]:
        path = url.removeprefix(BASE).split("?")[0]
        return table[path]

    return fetch


def test_the_canned_app_passes() -> None:
    status, lines = _run(_canned({}))
    assert status == 0, lines


def test_a_wrong_shape_fails_even_on_a_200() -> None:
    status, lines = _run(_canned({"/economy/growth": (200, '{"nope": 1}')}))
    assert status != 0 and lines[-1].startswith("FAIL") and "/economy/growth" in lines[-1], lines


def test_a_spa_route_that_answers_json_instead_of_the_shell_fails() -> None:
    status, lines = _run(_canned({"/train": (200, '{"detail": "Not Found"}')}))
    assert status != 0 and "/train" in lines[-1], lines


def test_an_unreachable_server_fails() -> None:
    status, lines = _run(lambda *_a: (0, "connection refused"))
    assert status != 0 and lines[-1].startswith("FAIL"), lines


def test_no_program_yet_is_skipped_loudly_not_failed() -> None:
    status, lines = _run(_canned({"/programs": (200, "[]")}))
    assert status == 0, lines
    assert [line for line in lines if line.startswith("skip")], lines


@needs_dist
def test_writes_nothing_and_opens_no_session(
    fetch: Recorder, seeded: Path, conn: sqlite3.Connection
) -> None:
    sessions = "SELECT count(*) FROM session"
    before_sessions = conn.execute(sessions).fetchone()[0]
    before = _digest(seeded)
    status, lines = _run(fetch)
    assert status == 0, lines
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert conn.execute(sessions).fetchone()[0] == before_sessions == 0
    assert _digest(seeded) == before, "the smoke changed the database"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _py(*args: str, env: dict[str, str]) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, env=env, check=True, capture_output=True)


@needs_dist
def test_the_command_line_smoke_passes_against_a_real_server_and_writes_nothing(tmp_path: Path) -> None:
    """The one test that exercises the default `curl` fetcher, the way
    `deploy.sh` runs it. Its own database, its own port (never 8000)."""
    db = tmp_path / "smoke.db"
    migrated = connect(db)
    run_migrations(migrated)
    migrated.close()
    env = {**os.environ, "LVTM_DB_PATH": str(db)}
    _py("scripts/habits.py", "--db", str(db), "add", "Gym", "--area", "Fitness", "--weekdays", "mon,wed,fri", env=env)
    _py("scripts/exercises.py", "--db", str(db), "import", "data/exercises.json", env=env)
    _py("scripts/seed_program.py", "--db", str(db), env=env)
    port = _free_port()
    assert port not in (8000, 5173, 4173)
    before = _digest(db)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.5)
        else:
            pytest.fail("the isolated server never came up")
        result = subprocess.run(
            [sys.executable, "scripts/smoke.py", f"http://127.0.0.1:{port}"],
            cwd=ROOT, capture_output=True, text=True,
        )
    finally:
        server.terminate()
        server.wait(timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.count("\nok") + result.stdout.startswith("ok") >= 9, result.stdout
    assert _digest(db) == before, "the smoke changed the database"
