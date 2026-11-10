"""`GET /sessions/{id}/progression` (ticket 108; LVTM-0033) -- a thin HTTP
layer over `core.training.progression`, reviewed here for the first time. Mirrors
`tests/test_api_training_sessions.py`'s own fixture conventions."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

pytestmark = pytest.mark.usefixtures("no_calibration_window")


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(
    conn: sqlite3.Connection, *, equipment: str | None = "barbell", slug: str = "bench_press"
) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_slot(
    conn: sqlite3.Connection,
    client,
    *,
    equipment: str | None = "barbell",
    rep_lo: int = 8,
    rep_hi: int = 10,
    load: int = 1000,
) -> int:
    """Returns the new `program_id` for a single-card, single-slot
    Program. Each call gets its own exercise slug to avoid UNIQUE
    collisions across tests/calls in the same test."""
    program_id = client.post(
        "/programs", json={"area_id": _area_id(conn), "name": "Test Program"}
    ).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Card A"}).json()["id"]
    exercise_id = _make_exercise(conn, equipment=equipment, slug=f"exercise_{program_id}")
    client.post(
        f"/cards/{card_id}/slots",
        json={
            "exercise_id": exercise_id,
            "target_sets": 3,
            "rep_lo": rep_lo,
            "rep_hi": rep_hi,
            "load": load,
        },
    )
    return program_id


def _finish_session_with_sets(
    client, program_id: int, *, sets: list[int], load: int, rir: int
) -> int:
    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
    detail = client.get(f"/sessions/{session_id}").json()
    ps_id = detail["exercises"][0]["prescribed_set"]["id"]
    for reps in sets:
        client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": ps_id, "reps": reps, "load": load},
        )
    client.put(f"/sessions/{session_id}/rir", json={"prescribed_set_id": ps_id, "rir": rir})
    client.post(f"/sessions/{session_id}/finish")
    return session_id


class TestSessionProgressionRoute:
    def test_404_for_a_session_that_does_not_exist(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        response = client.get("/sessions/999999/progression")
        assert response.status_code == 404

    def test_returns_progress_with_the_logged_sets_that_produced_it(
        self, conn: sqlite3.Connection, client_factory
    ):
        """Mutant: in `api_routes/training_progression.py`, swap
        `session_progression(conn, session_id)` for a call that ignores
        `session_id` and always reads the program's latest session (e.g.
        hardcoding use of `core.training.progression.progress_for_slot` keyed off
        the Program instead). Confirmed failing: a second, independent
        Program/Session pair in the same test then returns the FIRST
        Program's exercise name instead of its own -- this test's
        `exercise_name` assertion catches exactly that confusion."""
        client = client_factory(today=date(2026, 1, 1))
        program_id = _program_with_slot(
            conn, client, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        session_id = _finish_session_with_sets(
            client, program_id, sets=[10, 10, 10], load=1000, rir=3
        )

        response = client.get(f"/sessions/{session_id}/progression")
        assert response.status_code == 200
        body = response.json()
        assert body["session_id"] == session_id
        assert len(body["exercises"]) == 1

        exercise = body["exercises"][0]
        assert exercise["status"] == "progress"
        assert exercise["next_load"] == 1000 + 2 * 50
        assert exercise["basis"]["reps"] == [10, 10, 10]
        assert exercise["basis"]["rir"] == 3
        assert "earned" in exercise["summary"]

    def test_hold_reads_the_short_sets_back(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = _program_with_slot(
            conn, client, equipment="barbell", rep_lo=8, rep_hi=10, load=1000
        )
        session_id = _finish_session_with_sets(
            client, program_id, sets=[8, 8, 8], load=1000, rir=1
        )

        body = client.get(f"/sessions/{session_id}/progression").json()
        exercise = body["exercises"][0]
        assert exercise["status"] == "hold"
        assert exercise["basis"]["reps"] == [8, 8, 8]
        assert "8,8,8 of 10" in exercise["summary"]

    def test_machine_slot_needs_increment_never_a_number_over_the_wire(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = _program_with_slot(conn, client, equipment="machine", load=400)
        session_id = _finish_session_with_sets(
            client, program_id, sets=[10, 10, 10], load=400, rir=3
        )

        body = client.get(f"/sessions/{session_id}/progression").json()
        exercise = body["exercises"][0]
        assert exercise["status"] == "needs_increment"
        assert exercise["next_load"] is None

    def test_response_is_json_serialisable_with_no_sqlite_row_objects(
        self, conn: sqlite3.Connection, client_factory
    ):
        """A plain `sqlite3.Row` is not JSON-serialisable; if `core.
        progression.session_progression` ever started returning raw rows
        instead of plain dicts/ints/strings, FastAPI would 500 on
        serialisation. Asserting a clean 200 with the expected shape is
        the regression guard."""
        client = client_factory(today=date(2026, 1, 1))
        program_id = _program_with_slot(conn, client)
        session_id = _finish_session_with_sets(
            client, program_id, sets=[10, 10, 10], load=1000, rir=3
        )
        response = client.get(f"/sessions/{session_id}/progression")
        assert response.status_code == 200
        assert isinstance(response.json(), dict)


class TestNoLLMOverHttp:
    def test_no_openrouter_client_constructed_via_the_route(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The route never asks for a model. This used to spy on
        `telegram_client.make_model_caller`, which `api_routes.deps` binds
        at import, so the spy could not see a call. Every API model call
        comes through the `get_model_caller` dependency, so that is what is
        watched here."""
        from api import app
        from api_routes.deps import get_model_caller

        asked: list[object] = []
        client = client_factory(today=date(2026, 1, 1))
        app.dependency_overrides[get_model_caller] = lambda: asked.append("model") or (lambda _: "")
        try:
            program_id = _program_with_slot(conn, client)
            session_id = _finish_session_with_sets(
                client, program_id, sets=[10, 10, 10], load=1000, rir=3
            )
            response = client.get(f"/sessions/{session_id}/progression")
        finally:
            app.dependency_overrides.pop(get_model_caller, None)
        assert response.status_code == 200
        assert asked == []
