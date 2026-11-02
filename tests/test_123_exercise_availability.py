"""Ticket 123 -- per-exercise "not available at my gym" (migration 0038,
`core.training.exercise_availability`, `api_routes/training_availability.py`)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.training.coverage_logged import suggest_swap
from core.training.equipment import is_available, set_available
from core.training.exercise_availability import (
    is_unavailable,
    list_unavailable,
    mark_available,
    mark_unavailable,
)
from core.habits import ScheduleKind, create_habit
from core.training.programs import create_card, create_program
from core.training.sessions import open_session
from core.training.slots import create_slot
from core.sources import Source

TODAY = date(2026, 10, 12)


def _make_exercise(conn: sqlite3.Connection, slug: str, equipment: str | None = "machine") -> int:
    cur = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cur.lastrowid


def _open_session_with(conn: sqlite3.Connection, exercise_id: int) -> tuple[int, int]:
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    habit_id = create_habit(
        conn, area_id, "Gym Test", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3
    )
    program_id = create_program(conn, area_id, "P", today=date(2025, 1, 1), habit_id=habit_id)
    card_id = create_card(conn, program_id, "Card A")
    create_slot(conn, card_id, exercise_id, 2, 8, 10, load=0)
    return program_id, open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)


class TestCore:
    def test_marking_twice_does_not_duplicate_and_reports_no_change(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl")
        assert mark_unavailable(conn, ex, today=TODAY) is True
        assert mark_unavailable(conn, ex, today=TODAY) is False
        assert conn.execute("SELECT COUNT(*) c FROM exercise_unavailable").fetchone()["c"] == 1

    def test_second_mark_keeps_the_original_date(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl")
        mark_unavailable(conn, ex, today=date(2026, 10, 12))
        mark_unavailable(conn, ex, today=date(2026, 10, 20), note="checked twice")
        row = list_unavailable(conn)[0]
        assert row["noted_on"] == "2026-10-12"
        assert row["note"] == "checked twice"

    def test_list_returns_name_equipment_and_when(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl", "machine")
        mark_unavailable(conn, ex, today=TODAY, note="no machine")
        (row,) = list_unavailable(conn)
        assert row["exercise_id"] == ex
        assert row["name"] == "Lying Leg Curl"
        assert row["equipment"] == "machine"
        assert row["noted_on"] == "2026-10-12"
        assert row["note"] == "no machine"

    def test_mark_available_removes_and_a_second_call_reports_no_change(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl")
        mark_unavailable(conn, ex, today=TODAY)
        assert mark_available(conn, ex) is True
        assert not is_unavailable(conn, ex)
        assert mark_available(conn, ex) is False

    def test_unknown_exercise_raises(self, conn):
        with pytest.raises(ValueError):
            mark_unavailable(conn, 99999, today=TODAY)
        with pytest.raises(ValueError):
            mark_available(conn, 99999)

    def test_blank_note_is_stored_as_none(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl")
        mark_unavailable(conn, ex, today=TODAY, note="   ")
        assert list_unavailable(conn)[0]["note"] is None

    def test_non_string_note_is_refused(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl")
        with pytest.raises(ValueError):
            mark_unavailable(conn, ex, today=TODAY, note=5)  # type: ignore[arg-type]


class TestFrozenAndEquipmentUntouched:
    def test_flagging_leaves_an_open_sessions_prescribed_set_alone(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl")
        _, session_id = _open_session_with(conn, ex)
        before = [tuple(r) for r in conn.execute(
            "SELECT * FROM prescribed_set WHERE session_id = ?", (session_id,)).fetchall()]
        mark_unavailable(conn, ex, today=TODAY)
        after = [tuple(r) for r in conn.execute(
            "SELECT * FROM prescribed_set WHERE session_id = ?", (session_id,)).fetchall()]
        assert before and before == after

    def test_flagging_one_exercise_does_not_flip_its_equipment_class(self, conn):
        ex = _make_exercise(conn, "lying_leg_curl", "machine")
        mark_unavailable(conn, ex, today=TODAY)
        assert is_available(conn, "machine") is True

    def test_equipment_inventory_still_filters_swap_suggestions(self, conn):
        ex = _make_exercise(conn, "some_chest_barbell", "barbell")
        conn.execute("INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, 'chest', 'primary')", (ex,))
        conn.commit()
        assert ex not in {r["id"] for r in suggest_swap(conn, "chest")}
        set_available(conn, "barbell", True)
        assert ex in {r["id"] for r in suggest_swap(conn, "chest")}


class TestApi:
    def test_patch_then_list_round_trip(self, conn, client_factory):
        ex = _make_exercise(conn, "lying_leg_curl", "machine")
        client = client_factory(today=TODAY)
        r = client.patch(f"/exercises/{ex}/availability", json={"unavailable": True, "note": "n"})
        assert r.status_code == 200
        assert r.json() == {"exercise_id": ex, "unavailable": True}
        (row,) = client.get("/exercises/unavailable").json()
        assert row == {"exercise_id": ex, "name": "Lying Leg Curl", "equipment": "machine",
                       "noted_on": "2026-10-12", "note": "n"}
        assert client.patch(f"/exercises/{ex}/availability", json={"unavailable": False}).status_code == 200
        assert client.get("/exercises/unavailable").json() == []

    def test_noop_is_refused_not_ok(self, conn, client_factory):
        ex = _make_exercise(conn, "lying_leg_curl")
        client = client_factory(today=TODAY)
        r = client.patch(f"/exercises/{ex}/availability", json={"unavailable": False})
        assert r.status_code == 400
        client.patch(f"/exercises/{ex}/availability", json={"unavailable": True})
        r = client.patch(f"/exercises/{ex}/availability", json={"unavailable": True})
        assert r.status_code == 400 and "already" in r.json()["detail"]
        assert len(client.get("/exercises/unavailable").json()) == 1

    def test_unknown_exercise_is_404_even_with_a_bad_body(self, conn, client_factory):
        client = client_factory(today=TODAY)
        assert client.patch("/exercises/99999/availability", json={"unavailable": True}).status_code == 404
        assert client.patch("/exercises/99999/availability", json={"unavailable": "yes"}).status_code == 404

    @pytest.mark.parametrize("bad", ["yes", 1, None])
    def test_non_bool_unavailable_is_400(self, conn, client_factory, bad):
        ex = _make_exercise(conn, "lying_leg_curl")
        r = client_factory(today=TODAY).patch(f"/exercises/{ex}/availability", json={"unavailable": bad})
        assert r.status_code == 400

    def test_extra_field_is_rejected(self, conn, client_factory):
        ex = _make_exercise(conn, "lying_leg_curl")
        r = client_factory(today=TODAY).patch(
            f"/exercises/{ex}/availability", json={"unavailable": True, "equipment": "x"})
        assert r.status_code == 422

    def test_unavailable_path_is_not_swallowed_by_the_id_route(self, conn, client_factory):
        assert client_factory(today=TODAY).get("/exercises/unavailable").status_code == 200

    def test_open_session_still_renders_the_flagged_exercise(self, conn, client_factory):
        ex = _make_exercise(conn, "lying_leg_curl")
        _, session_id = _open_session_with(conn, ex)
        client = client_factory(today=TODAY)
        client.patch(f"/exercises/{ex}/availability", json={"unavailable": True})
        body = client.get(f"/sessions/{session_id}").json()
        assert [e["prescribed_set"]["exercise_id"] for e in body["exercises"]] == [ex]
