"""`POST /sessions/{id}/sets`, `DELETE /sets/{id}`, `PUT /sessions/{id}/rir`,
`POST /sessions/{id}/finish` (ticket 107c) -- the per-set logging HTTP
layer over `core.training.session_log`/`core.training.sessions`. Split from
`tests/test_api_training_sessions.py` to stay under this project's
~300-line convention, mirroring `core/training/session_log.py`'s own split off
`core/training/sessions.py`."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, slug: str = "bench_press") -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


def _open_session(conn: sqlite3.Connection, client) -> tuple[int, int]:
    """`(session_id, prescribed_set_id)` for a freshly opened one-Slot
    Session. Each call gets its own Program/Card/Exercise/slug, so calling
    this twice in one test (to get two independent Sessions) never
    collides on `exercise.slug`'s UNIQUE constraint."""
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


class TestLogSet:
    def test_log_set_returns_id_and_writes_source_web(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 135},
        )
        assert response.status_code == 201
        logged_set_id = response.json()["id"]
        row = conn.execute(
            "SELECT * FROM logged_set WHERE id = ?", (logged_set_id,)
        ).fetchone()
        assert row["reps"] == 10
        assert row["load"] == 135
        assert row["set_no"] == 1
        assert row["source"] == Source.WEB.value  # the stored value, never test-supplied

    def test_log_set_numbers_sets_sequentially(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        for _ in range(3):
            client.post(
                f"/sessions/{session_id}/sets",
                json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 135},
            )
        rows = conn.execute(
            "SELECT set_no FROM logged_set WHERE prescribed_set_id = ? ORDER BY set_no",
            (prescribed_set_id,),
        ).fetchall()
        assert [r["set_no"] for r in rows] == [1, 2, 3]

    def test_log_set_rejects_a_float_load(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 22.5},
        )
        assert response.status_code == 400

    def test_log_set_rejects_a_boolean_reps(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": True, "load": 135},
        )
        assert response.status_code == 400

    def test_log_set_404s_for_unknown_session(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.post(
            "/sessions/999999/sets", json={"prescribed_set_id": 1, "reps": 10, "load": 135}
        )
        assert response.status_code == 404

    def test_log_set_400s_for_a_prescribed_set_from_a_different_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, _ = _open_session(conn, client)
        _, other_prescribed_set_id = _open_session(conn, client)
        response = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": other_prescribed_set_id, "reps": 10, "load": 135},
        )
        assert response.status_code == 400

    def test_log_set_refuses_against_a_finished_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        client.post(f"/sessions/{session_id}/finish")
        response = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 135},
        )
        assert response.status_code == 400


class TestVoidSet:
    def test_void_set_marks_it_voided(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        logged_set_id = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 135},
        ).json()["id"]
        response = client.delete(f"/sets/{logged_set_id}")
        assert response.status_code == 204
        assert conn.execute(
            "SELECT voided_at FROM logged_set WHERE id = ?", (logged_set_id,)
        ).fetchone()["voided_at"] is not None

    def test_void_set_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.delete("/sets/999999")
        assert response.status_code == 404

    def test_void_set_is_allowed_against_a_finished_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        """⚠️ Ticket 109 (LVTM-0034) reverses the pre-109 refusal: voiding
        an existing logged set can only ever LOWER a graded day's
        Completeness, so it is the one lowers-only Correction
        (LVTM-0025) allowed through a finished Session."""
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        logged_set_id = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 135},
        ).json()["id"]
        client.post(f"/sessions/{session_id}/finish")
        response = client.delete(f"/sets/{logged_set_id}")
        assert response.status_code == 204

    def test_void_set_route_passes_the_requests_own_today_to_the_repair_hook(
        self, conn: sqlite3.Connection, client_factory, monkeypatch: pytest.MonkeyPatch
    ):
        """M3: a wrong `today` at `void_set_route` isn't cosmetic --
        `apply_correction_xp_high_water` OVERWRITES `xp_high_water` with
        a re-fold AT that date, so it could zero the Level."""
        import core.training.session_log as session_log_module

        captured: dict[str, date] = {}
        def _fake_on_correction(conn, today, repaired_on):
            captured["today"] = today

        monkeypatch.setattr(session_log_module, "on_correction", _fake_on_correction)

        client = client_factory(today=date(2026, 3, 15))
        session_id, prescribed_set_id = _open_session(conn, client)
        logged_set_id = client.post(
            f"/sessions/{session_id}/sets",
            json={"prescribed_set_id": prescribed_set_id, "reps": 10, "load": 135},
        ).json()["id"]
        response = client.delete(f"/sets/{logged_set_id}")
        assert response.status_code == 204
        assert captured["today"] == date(2026, 3, 15)


class TestSetRir:
    def test_set_rir_writes_the_value(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.put(
            f"/sessions/{session_id}/rir",
            json={"prescribed_set_id": prescribed_set_id, "rir": 1},
        )
        assert response.status_code == 200
        row = conn.execute(
            "SELECT rir FROM session_rir WHERE prescribed_set_id = ?", (prescribed_set_id,)
        ).fetchone()
        assert row["rir"] == 1

    def test_set_rir_overwrites_in_place_rather_than_appending(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        client.put(
            f"/sessions/{session_id}/rir", json={"prescribed_set_id": prescribed_set_id, "rir": 3}
        )
        client.put(
            f"/sessions/{session_id}/rir", json={"prescribed_set_id": prescribed_set_id, "rir": 0}
        )
        rows = conn.execute(
            "SELECT rir FROM session_rir WHERE prescribed_set_id = ?", (prescribed_set_id,)
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["rir"] == 0

    def test_set_rir_rejects_an_off_list_value(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        response = client.put(
            f"/sessions/{session_id}/rir",
            json={"prescribed_set_id": prescribed_set_id, "rir": 2},
        )
        assert response.status_code == 400

    def test_set_rir_404s_for_unknown_session(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.put(
            "/sessions/999999/rir", json={"prescribed_set_id": 1, "rir": 1}
        )
        assert response.status_code == 404

    def test_set_rir_refuses_against_a_finished_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, prescribed_set_id = _open_session(conn, client)
        client.post(f"/sessions/{session_id}/finish")
        response = client.put(
            f"/sessions/{session_id}/rir",
            json={"prescribed_set_id": prescribed_set_id, "rir": 1},
        )
        assert response.status_code == 400


class TestFinishSession:
    def test_finish_session_writes_finished_at(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, _ = _open_session(conn, client)
        response = client.post(f"/sessions/{session_id}/finish")
        assert response.status_code == 200
        assert conn.execute(
            "SELECT finished_at FROM session WHERE id = ?", (session_id,)
        ).fetchone()["finished_at"] is not None

    def test_finish_session_404s_for_unknown_id(self, conn: sqlite3.Connection, client_factory):
        client = client_factory()
        response = client.post("/sessions/999999/finish")
        assert response.status_code == 404

    def test_finish_session_route_passes_the_requests_own_today_to_the_repair_hook(
        self, conn: sqlite3.Connection, client_factory, monkeypatch: pytest.MonkeyPatch
    ):
        """M3: the sibling of `void_set_route`'s own test above."""
        import core.training.sessions as sessions_module

        captured: dict[str, date] = {}
        def _fake_on_backfill(conn, today, repaired_on):
            captured["today"] = today

        monkeypatch.setattr(sessions_module, "on_backfill", _fake_on_backfill)

        client = client_factory(today=date(2026, 3, 15))
        session_id, _ = _open_session(conn, client)
        response = client.post(f"/sessions/{session_id}/finish")
        assert response.status_code == 200
        assert captured["today"] == date(2026, 3, 15)

    def test_finishing_an_already_finished_session_is_refused(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=date(2026, 1, 1))
        session_id, _ = _open_session(conn, client)
        client.post(f"/sessions/{session_id}/finish")
        response = client.post(f"/sessions/{session_id}/finish")
        assert response.status_code == 400
