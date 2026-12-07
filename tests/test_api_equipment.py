"""`GET /equipment`, `PATCH /equipment/{equipment}` (ticket 112b) -- a
thin HTTP layer over `core.training.equipment` (ticket 112a), reviewed here for the
first time. Focuses on what only the HTTP layer can get wrong: the 400
mapping for both an unknown equipment class and a refused no-op, the
response shape, and that a toggle never reaches into a frozen Session's
own prescribed_set (mirroring `tests/test_equipment.py`'s own `core`-level
proof of the same guarantee, at the HTTP layer this time)."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.training.equipment import DEFAULT_AVAILABLE
from core.training.exercises import EQUIPMENT
from core.habits import ScheduleKind, create_habit
from core.training.programs import create_card, create_program
from core.training.sessions import open_session
from core.training.slots import create_slot
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestListEquipment:
    def test_returns_all_twelve_classes_alphabetically(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.get("/equipment")
        assert response.status_code == 200
        rows = response.json()
        assert [r["equipment"] for r in rows] == sorted(EQUIPMENT)
        assert len(rows) == 12

    def test_matches_the_apartment_gym_default(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        rows = client.get("/equipment").json()
        available = {r["equipment"] for r in rows if r["available"]}
        assert available == DEFAULT_AVAILABLE

    def test_barbell_is_off_by_default(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        rows = {r["equipment"]: r["available"] for r in client.get("/equipment").json()}
        assert rows["barbell"] is False


class TestSetEquipmentAvailable:
    def test_turning_barbell_on_returns_the_new_state(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.patch("/equipment/barbell", json={"available": True})
        assert response.status_code == 200
        assert response.json() == {"equipment": "barbell", "available": True}

        rows = {r["equipment"]: r["available"] for r in client.get("/equipment").json()}
        assert rows["barbell"] is True

    def test_a_noop_write_is_refused_not_silently_ok(
        self, conn: sqlite3.Connection, client_factory
    ):
        """`dumbbell` is already available by default (112a's seed) --
        asking to set it available again must 400, never a false
        `{"ok": true}` (CLAUDE.md's own "a write that changes nothing must
        never answer ok")."""
        client = client_factory()
        response = client.patch("/equipment/dumbbell", json={"available": True})
        assert response.status_code == 400
        assert "already marked" in response.json()["detail"]

        # And the inventory genuinely didn't move.
        rows = {r["equipment"]: r["available"] for r in client.get("/equipment").json()}
        assert rows["dumbbell"] is True

    def test_unknown_equipment_class_400s(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.patch("/equipment/resistance_laser", json={"available": False})
        assert response.status_code == 400
        assert "is not one of" in response.json()["detail"]

    def test_rejects_an_extra_field(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.patch(
            "/equipment/barbell", json={"available": True, "reps": 5}
        )
        assert response.status_code == 422

    def test_rejects_a_missing_available_field(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory()
        response = client.patch("/equipment/barbell", json={})
        assert response.status_code == 422


class TestNeverTouchesFrozenHistory:
    def test_marking_dumbbell_unavailable_leaves_a_frozen_prescribed_set_untouched(
        self, conn: sqlite3.Connection, client_factory
    ):
        """Mirrors `tests/test_equipment.py`'s `core`-level proof of the
        same guarantee, exercised here through the HTTP route instead of
        calling `core.training.equipment.set_available` directly -- ticket 112's
        test 7, at this layer."""
        client = client_factory(today=date(2026, 1, 1))
        area_id = _area_id(conn)
        exercise_id = conn.execute(
            "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
            "VALUES ('Dumbbell_Bench_HTTP_Test', 'Dumbbell Bench HTTP Test', 'dumbbell', "
            "'beginner', '[]', '[]')"
        ).lastrowid
        conn.commit()
        habit_id = create_habit(
            conn, area_id, "Gym HTTP Test", ScheduleKind.N_PER_WEEK, date(2025, 1, 1), n_per_week=3
        )
        program_id = create_program(
            conn, area_id, "HTTP Test Program", today=date(2025, 1, 1), habit_id=habit_id
        )
        card_id = create_card(conn, program_id, "Card A")
        create_slot(conn, card_id, exercise_id, 3, 8, 10, load=0)
        session_id = open_session(conn, program_id, date(2026, 1, 1), source=Source.SCRIPT)

        before = conn.execute(
            "SELECT exercise_id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchall()

        response = client.patch("/equipment/dumbbell", json={"available": False})
        assert response.status_code == 200

        after = conn.execute(
            "SELECT exercise_id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchall()
        assert [r["exercise_id"] for r in before] == [r["exercise_id"] for r in after] == [
            exercise_id
        ]
