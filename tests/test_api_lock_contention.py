"""`sqlite3.OperationalError` (sustained write contention, past even the
10s `busy_timeout` set in `core.db.connect`/`api_routes.deps`) maps to a
clean, retryable 503 -- never an unhandled 500 traceback. Real contention
is slow and flaky to reproduce deterministically in a test, so this pins
the exception-handler wiring directly: a route that raises the exact
error FastAPI's registered handler is built to catch."""
from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from api import app


def test_operational_error_maps_to_a_clean_retryable_503():
    @app.get("/__test_only_raise_locked__")
    def _raise_locked() -> None:
        raise sqlite3.OperationalError("database is locked")

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            response = client.get("/__test_only_raise_locked__")
    finally:
        app.router.routes = [
            r for r in app.router.routes if getattr(r, "path", None) != "/__test_only_raise_locked__"
        ]

    assert response.status_code == 503
    body = response.json()
    assert body["error"] == "database_busy"
    assert body["retry"] is True
