"""`PUT /sessions/{id}/correct` (ticket 109) -- the HTTP layer over
`core.training.session_correction.correct_prescription`, mirroring
`tests/test_api_training_session_log.py`'s own fixture shape."""
from __future__ import annotations

import sqlite3
from datetime import date


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, slug: str) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


def _open_session(conn: sqlite3.Connection, client) -> tuple[int, int]:
    program_id = client.post(
        "/programs", json={"area_id": _area_id(conn), "name": "PPL"}
    ).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
    exercise_id = _make_exercise(conn, slug=f"bench_press_{program_id}")
    client.post(
        f"/cards/{card_id}/slots",
        json={"exercise_id": exercise_id, "target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 135},
    )
    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
    prescribed_set_id = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["id"]
    return session_id, prescribed_set_id


class TestCorrectPrescription:
    def test_correct_prescription_overwrites_all_four_fields(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.put(
            f"/sessions/{session_id}/correct",
            json={
                "prescribed_set_id": prescribed_set_id,
                "target_sets": 5,
                "rep_lo": 6,
                "rep_hi": 10,
                "load": 225,
            },
        )
        assert response.status_code == 200
        assert response.json() == {"ok": True}
        row = conn.execute(
            "SELECT target_sets, rep_lo, rep_hi, load FROM prescribed_set WHERE id = ?",
            (prescribed_set_id,),
        ).fetchone()
        assert dict(row) == {"target_sets": 5, "rep_lo": 6, "rep_hi": 10, "load": 225}

    def test_correct_prescription_works_after_finish(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        client.post(f"/sessions/{session_id}/finish")
        response = client.put(
            f"/sessions/{session_id}/correct",
            json={
                "prescribed_set_id": prescribed_set_id,
                "target_sets": 1,
                "rep_lo": 8,
                "rep_hi": 12,
                "load": 135,
            },
        )
        assert response.status_code == 200

    def test_a_bool_in_target_sets_is_refused(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.put(
            f"/sessions/{session_id}/correct",
            json={
                "prescribed_set_id": prescribed_set_id,
                "target_sets": True,
                "rep_lo": 8,
                "rep_hi": 12,
                "load": 135,
            },
        )
        assert response.status_code == 400

    def test_correct_prescription_404s_against_a_missing_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        response = client.put(
            "/sessions/999999/correct",
            json={
                "prescribed_set_id": 1,
                "target_sets": 5,
                "rep_lo": 6,
                "rep_hi": 10,
                "load": 225,
            },
        )
        assert response.status_code == 404

    def test_correct_prescription_refuses_against_a_voided_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        """M4: `core.training.session_correction.correct_prescription`'s own
        docstring claims 'only a VOIDED Session refuses this' -- swapping
        `_require_live_session` for `get_session_or_raise` inside
        `correct_prescription` would let this through, since a VOIDED
        session still `get_session_or_raise`s fine (it is soft-deleted,
        not gone). This is the one case that must still be refused."""
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        client.delete(f"/sessions/{session_id}")
        response = client.put(
            f"/sessions/{session_id}/correct",
            json={
                "prescribed_set_id": prescribed_set_id,
                "target_sets": 5,
                "rep_lo": 6,
                "rep_hi": 10,
                "load": 225,
            },
        )
        assert response.status_code == 400
