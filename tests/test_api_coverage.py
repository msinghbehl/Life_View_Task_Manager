"""`GET /coverage`, `GET /coverage/swap` (ticket 110) -- a thin HTTP layer
over `core.training.coverage_logged`, reviewed here for the first time. Focuses on
what only the HTTP layer can get wrong: 404 vs 400, the `Fraction`-to-
`float` conversion at the boundary, the secondary-weight disclosure
actually appearing on the wire, and -- the one thing this route must
never do -- `GET /coverage/swap` writing anything at all."""
from __future__ import annotations

import sqlite3
from datetime import date


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(
    conn: sqlite3.Connection,
    slug: str,
    muscles: list[tuple[str, str]],
    *,
    equipment: str | None = None,
) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, equipment) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    exercise_id = cursor.lastrowid
    for muscle, role in muscles:
        conn.execute(
            "INSERT INTO exercise_muscle (exercise_id, muscle, role) VALUES (?, ?, ?)",
            (exercise_id, muscle, role),
        )
    conn.commit()
    return exercise_id


def _program_card_slot(conn: sqlite3.Connection, client, exercise_id: int) -> tuple[int, int]:
    program_id = client.post(
        "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
    ).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
    client.post(
        f"/cards/{card_id}/slots",
        json={"exercise_id": exercise_id, "target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 0},
    )
    return program_id, card_id


def _finished_session_with_sets(
    conn: sqlite3.Connection, client, program_id: int, *, sets_logged: int
) -> None:
    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
    prescribed_set_id = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["id"]
    for _ in range(sets_logged):
        client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 0},
        )
    client.post(f"/sessions/{session_id}/finish")


class TestGetCoverage:
    def test_returns_weekly_sets_and_status_per_muscle(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        exercise_id = _make_exercise(
            conn, "bench_press", [("chest", "primary"), ("triceps", "secondary")]
        )
        program_id, _ = _program_card_slot(conn, client, exercise_id)
        _finished_session_with_sets(conn, client, program_id, sets_logged=2)

        response = client.get(f"/coverage?program_id={program_id}&window=7d")
        assert response.status_code == 200
        body = response.json()
        by_muscle = {item["muscle"]: item for item in body["items"]}
        assert by_muscle["chest"]["weekly_sets"] == 2.0
        assert by_muscle["chest"]["banded"] is True
        assert by_muscle["triceps"]["weekly_sets"] == 1.0  # 2 sets * 0.5

    def test_states_the_secondary_weight_convention_on_the_response(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        program_id, _ = _program_card_slot(conn, client, exercise_id)
        _finished_session_with_sets(conn, client, program_id, sets_logged=1)

        body = client.get(f"/coverage?program_id={program_id}&window=7d").json()
        assert body["secondary_weight"] == 0.5
        assert "0.5" in body["secondary_weight_note"] or "half" in body["secondary_weight_note"]
        assert "convention" in body["secondary_weight_note"]

    def test_a_support_muscle_carries_no_band_and_is_never_below_mv(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        exercise_id = _make_exercise(conn, "farmers_carry", [("forearms", "secondary")])
        program_id, _ = _program_card_slot(conn, client, exercise_id)
        _finished_session_with_sets(conn, client, program_id, sets_logged=1)

        body = client.get(f"/coverage?program_id={program_id}&window=7d").json()
        by_muscle = {item["muscle"]: item for item in body["items"]}
        assert by_muscle["forearms"]["status"] == "unbanded"
        assert by_muscle["forearms"]["band"] is None
        assert by_muscle["forearms"]["banded"] is False

    def test_404s_for_an_unknown_program(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        response = client.get("/coverage?program_id=999999&window=7d")
        assert response.status_code == 404

    def test_400s_for_an_off_list_window(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        program_id, _ = _program_card_slot(conn, client, exercise_id)
        response = client.get(f"/coverage?program_id={program_id}&window=14d")
        assert response.status_code == 400

    def test_defaults_to_7d(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        exercise_id = _make_exercise(conn, "bench_press", [("chest", "primary")])
        program_id, _ = _program_card_slot(conn, client, exercise_id)
        response = client.get(f"/coverage?program_id={program_id}")
        assert response.status_code == 200
        assert response.json()["window"] == "7d"


class TestSuggestSwap:
    def test_never_writes_any_row(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        _make_exercise(conn, "standing_calf_raise", [("calves", "primary")], equipment="dumbbell")
        before = [dict(row) for row in conn.execute("SELECT * FROM exercise").fetchall()]
        before_programs = conn.execute("SELECT COUNT(*) AS n FROM program").fetchone()["n"]

        response = client.get("/coverage/swap?muscle=calves")
        assert response.status_code == 200

        after = [dict(row) for row in conn.execute("SELECT * FROM exercise").fetchall()]
        after_programs = conn.execute("SELECT COUNT(*) AS n FROM program").fetchone()["n"]
        assert before == after
        assert before_programs == after_programs

    def test_respects_the_equipment_inventory(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        # `barbell` is OFF by `core.training.equipment`'s apartment-gym default
        # (migration 0032); `dumbbell` is ON.
        _make_exercise(conn, "barbell_squat", [("quadriceps", "primary")], equipment="barbell")
        available_id = _make_exercise(
            conn, "dumbbell_squat", [("quadriceps", "primary")], equipment="dumbbell"
        )
        body = client.get("/coverage/swap?muscle=quadriceps").json()
        assert [item["id"] for item in body["items"]] == [available_id]

    def test_400s_for_an_off_list_muscle(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        response = client.get("/coverage/swap?muscle=not-a-muscle")
        assert response.status_code == 400

    def test_carries_the_secondary_weight_note_too(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        _make_exercise(conn, "standing_calf_raise", [("calves", "primary")], equipment="dumbbell")
        body = client.get("/coverage/swap?muscle=calves").json()
        assert "convention" in body["secondary_weight_note"]
