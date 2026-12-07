"""`GET/POST/PATCH/DELETE /programs` (ticket 107c) -- a thin HTTP layer over
`core.training.programs`, reviewed here for the first time (the routes were written
by a prior worker and never tested). Card routes live in
`tests/test_api_training_cards.py`, split out to stay under this project's
~300-line file convention, mirroring `api_routes/training_programs.py`'s
own Program/Card split. `core.training.programs` itself already has deep coverage
in `tests/test_programs.py`/`test_program_active.py`; this file focuses on
what only the HTTP layer can get wrong: status codes, 404 vs 400, the
whitelist (`extra="forbid"`) refusing a field that belongs to a different
entity kind, and `today` actually being the request's injected value
rather than the real wall clock."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.habits import ScheduleKind, create_habit


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_habit(conn: sqlite3.Connection, name: str = "Gym") -> int:
    return create_habit(
        conn, _area_id(conn), name, ScheduleKind.N_PER_WEEK, date(2026, 1, 1), n_per_week=3
    )


class TestProgramCrud:
    def test_create_program_returns_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        response = client.post("/programs", json={"area_id": _area_id(conn), "name": "PPL"})
        assert response.status_code == 201
        program_id = response.json()["id"]
        row = conn.execute("SELECT * FROM program WHERE id = ?", (program_id,)).fetchone()
        assert row["name"] == "PPL"
        assert row["active"] == 1

    def test_create_program_establishes_active_version_at_the_injected_today(
        self, conn: sqlite3.Connection, client_factory
    ):
        """`create_program` takes `today` as an explicit parameter (never
        the wall clock, LVTM-0008) -- proves the route actually plumbs
        `Depends(get_today)` through rather than dropping it."""
        fixed_today = date(2020, 6, 15)
        client = client_factory(today=fixed_today)
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        version = conn.execute(
            "SELECT effective_from FROM program_active_version WHERE program_id = ?",
            (program_id,),
        ).fetchone()
        assert version["effective_from"] == fixed_today.isoformat()

    def test_create_program_404_shaped_area_is_400(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        response = client.post("/programs", json={"area_id": 999999, "name": "PPL"})
        assert response.status_code == 400

    def test_get_program_includes_cards_and_slots(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]

        response = client.get(f"/programs/{program_id}")
        assert response.status_code == 200
        body = response.json()
        assert body["id"] == program_id
        assert len(body["cards"]) == 1
        assert body["cards"][0]["id"] == card_id
        assert body["cards"][0]["slots"] == []

    def test_get_program_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.get("/programs/999999")
        assert response.status_code == 404

    def test_list_programs(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        client.post("/programs", json={"area_id": _area_id(conn), "name": "PPL"})
        client.post("/programs", json={"area_id": _area_id(conn), "name": "Upper/Lower"})
        response = client.get("/programs")
        assert response.status_code == 200
        assert {row["name"] for row in response.json()} == {"PPL", "Upper/Lower"}

    def test_edit_program_updates_name(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        response = client.patch(f"/programs/{program_id}", json={"name": "Upper/Lower"})
        assert response.status_code == 200
        assert conn.execute(
            "SELECT name FROM program WHERE id = ?", (program_id,)
        ).fetchone()["name"] == "Upper/Lower"

    def test_edit_program_clears_habit_id_with_explicit_null(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        habit_id = _make_habit(conn)
        program_id = client.post(
            "/programs",
            json={"area_id": _area_id(conn), "name": "PPL", "habit_id": habit_id},
        ).json()["id"]
        response = client.patch(f"/programs/{program_id}", json={"habit_id": None})
        assert response.status_code == 200
        assert conn.execute(
            "SELECT habit_id FROM program WHERE id = ?", (program_id,)
        ).fetchone()["habit_id"] is None

    def test_edit_program_with_empty_body_refuses_rather_than_false_success(
        self, conn: sqlite3.Connection, client_factory
    ):
        """CLAUDE.md: 'a write that changes nothing must never answer ok'.
        `core.training.programs.edit_program` already refuses an all-default call;
        this proves the route surfaces that refusal as 4xx rather than a
        false `200 {"ok": true}`."""
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        response = client.patch(f"/programs/{program_id}", json={})
        assert response.status_code == 400

    def test_edit_program_refuses_a_field_belonging_to_a_different_kind(
        self, conn: sqlite3.Connection, client_factory
    ):
        """The whitelist mechanic for these routes: each kind gets its own
        Pydantic model with `extra="forbid"`, so a Slot's `target_sets`
        sent to `PATCH /programs/{id}` is rejected before any handler code
        runs -- ticket 32's whitelist-not-blacklist, expressed structurally
        rather than as a lookup table."""
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        response = client.patch(f"/programs/{program_id}", json={"target_sets": 3})
        assert response.status_code == 422

    def test_edit_program_active_requires_the_injected_today_not_the_wall_clock(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2020, 6, 15))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        response = client.patch(f"/programs/{program_id}", json={"active": False})
        assert response.status_code == 200
        # A Supersede lands at the NEXT day boundary, never today itself.
        rows = conn.execute(
            "SELECT effective_from, active FROM program_active_version "
            "WHERE program_id = ? ORDER BY effective_from",
            (program_id,),
        ).fetchall()
        assert [r["effective_from"] for r in rows] == ["2020-06-15", "2020-06-16"]

    def test_edit_program_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        response = client.patch("/programs/999999", json={"name": "x"})
        assert response.status_code == 404

    def test_delete_program_is_soft(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        response = client.delete(f"/programs/{program_id}")
        assert response.status_code == 204
        assert conn.execute(
            "SELECT deleted_at FROM program WHERE id = ?", (program_id,)
        ).fetchone()["deleted_at"] is not None

    def test_delete_program_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.delete("/programs/999999")
        assert response.status_code == 404

    def test_delete_program_twice_is_400_not_204_again(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        program_id = client.post(
            "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
        ).json()["id"]
        client.delete(f"/programs/{program_id}")
        response = client.delete(f"/programs/{program_id}")
        assert response.status_code == 400

