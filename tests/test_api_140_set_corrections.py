"""Ticket 140: `POST /sessions/{id}/sets` takes a per-set `rir`, `PUT /sets/{id}`
corrects a logged set, and `GET /sessions/{id}` reports effort per set."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

_TODAY = date(2026, 3, 15)


def _open_session(conn: sqlite3.Connection, client) -> tuple[int, int]:
    """`(session_id, prescribed_set_id)` for a fresh one-Slot Session (3x8-12@135)."""
    area_id = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program_id = client.post("/programs", json={"area_id": area_id, "name": "PPL"}).json()["id"]
    card_id = client.post(f"/programs/{program_id}/cards", json={"name": "Push"}).json()["id"]
    exercise_id = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, 'Press', 'beginner', '[]', '[]')",
        (f"press_{program_id}",),
    ).lastrowid
    conn.commit()
    client.post(
        f"/cards/{card_id}/slots",
        json={"exercise_id": exercise_id, "target_sets": 3, "rep_lo": 8, "rep_hi": 12, "load": 135},
    )
    session_id = client.post("/sessions", json={"program_id": program_id}).json()["id"]
    ps_id = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["id"]
    return session_id, ps_id


def _log(client, session_id, ps_id, **fields) -> dict:
    body = {"prescribed_set_id": ps_id, "reps": 10, "load": 135, **fields}
    return client.post(f"/sessions/{session_id}/sets", json=body)


def _detail_sets(client, session_id) -> list[dict]:
    return client.get(f"/sessions/{session_id}").json()["exercises"][0]["logged_sets"]


class TestLogWithEffort:
    def test_rir_is_stored_per_set(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _open_session(conn, client)
        _log(client, session_id, ps_id, rir=3)
        _log(client, session_id, ps_id, rir=0)
        _log(client, session_id, ps_id, rir=2)
        _log(client, session_id, ps_id, rir=1)
        _log(client, session_id, ps_id)
        assert [s["rir"] for s in _detail_sets(client, session_id)] == [3, 0, 2, 1, None]

    @pytest.mark.parametrize("bad", [True, 4, -1, "3"])
    def test_an_invalid_rir_is_a_400_and_writes_nothing(
        self, conn: sqlite3.Connection, client_factory, bad
    ):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _open_session(conn, client)
        assert _log(client, session_id, ps_id, rir=bad).status_code == 400
        assert _detail_sets(client, session_id) == []

    def test_the_session_detail_has_no_exercise_level_rir(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _open_session(conn, client)
        _log(client, session_id, ps_id, rir=1)
        exercise = client.get(f"/sessions/{session_id}").json()["exercises"][0]
        assert "rir" not in exercise
        assert exercise["logged_sets"][0]["replaces_id"] is None


class TestPutSet:
    def _logged(self, conn, client, **fields):
        session_id, ps_id = _open_session(conn, client)
        logged_id = _log(client, session_id, ps_id, **fields).json()["id"]
        return session_id, ps_id, logged_id

    @pytest.mark.parametrize("finish", [False, True], ids=["open", "finished"])
    def test_corrects_the_set_and_answers_the_new_id(
        self, conn: sqlite3.Connection, client_factory, finish
    ):
        client = client_factory(today=_TODAY)
        session_id, _, logged_id = self._logged(conn, client, load=35)
        if finish:
            client.post(f"/sessions/{session_id}/finish")
        response = client.put(f"/sets/{logged_id}", json={"reps": 12, "load": 135, "rir": 1})
        assert response.status_code == 200
        new_id = response.json()["id"]
        assert new_id != logged_id
        [shown] = _detail_sets(client, session_id)
        assert shown == {
            **shown, "id": new_id, "reps": 12, "load": 135, "rir": 1, "replaces_id": logged_id,
            "set_no": 1,
        }
        assert conn.execute(
            "SELECT voided_at FROM logged_set WHERE id = ?", (logged_id,)
        ).fetchone()[0] is not None

    def test_passes_the_requests_own_today_to_the_repair_hook(
        self, conn: sqlite3.Connection, client_factory, monkeypatch: pytest.MonkeyPatch
    ):
        import core.training.session_correction as correction_module

        captured: dict[str, date] = {}
        monkeypatch.setattr(
            correction_module, "on_correction", lambda conn, today, repaired_on: captured.update(today=today)
        )
        client = client_factory(today=_TODAY)
        _, _, logged_id = self._logged(conn, client)
        assert client.put(f"/sets/{logged_id}", json={"reps": 9, "load": 135, "rir": None}).status_code == 200
        assert captured["today"] == _TODAY

    def test_a_correction_that_changes_nothing_is_a_400(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=_TODAY)
        _, _, logged_id = self._logged(conn, client, rir=3)
        response = client.put(f"/sets/{logged_id}", json={"reps": 10, "load": 135, "rir": 3})
        assert response.status_code == 400
        assert conn.execute("SELECT COUNT(*) FROM logged_set").fetchone()[0] == 1

    @pytest.mark.parametrize(
        "body",
        [
            {"reps": 10, "load": -1, "rir": None},
            {"reps": True, "load": 135, "rir": None},
            {"reps": 10, "load": 135, "rir": 4},
            {"reps": 10, "load": 135, "rir": True},
        ],
    )
    def test_an_invalid_value_is_a_400(self, conn: sqlite3.Connection, client_factory, body):
        client = client_factory(today=_TODAY)
        _, _, logged_id = self._logged(conn, client)
        assert client.put(f"/sets/{logged_id}", json=body).status_code == 400
        assert conn.execute("SELECT COUNT(*) FROM logged_set").fetchone()[0] == 1

    def test_an_unknown_id_is_a_404(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        response = client.put("/sets/999999", json={"reps": 9, "load": 135, "rir": None})
        assert response.status_code == 404

    def test_an_already_voided_set_is_a_400(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        _, _, logged_id = self._logged(conn, client)
        client.delete(f"/sets/{logged_id}")
        assert client.put(f"/sets/{logged_id}", json={"reps": 9, "load": 135, "rir": None}).status_code == 400

    @pytest.mark.parametrize(
        "extra", [{"prescribed_set_id": 1}, {"set_no": 2}, {"source": "bot"}, {"note": "x"}]
    )
    def test_an_unknown_body_key_is_a_422_and_writes_nothing(
        self, conn: sqlite3.Connection, client_factory, extra
    ):
        client = client_factory(today=_TODAY)
        _, _, logged_id = self._logged(conn, client)
        response = client.put(
            f"/sets/{logged_id}", json={"reps": 9, "load": 135, "rir": None, **extra}
        )
        assert response.status_code == 422
        assert conn.execute("SELECT COUNT(*) FROM logged_set").fetchone()[0] == 1

    @pytest.mark.parametrize("missing", ["reps", "load", "rir"])
    def test_every_field_is_required(self, conn: sqlite3.Connection, client_factory, missing):
        client = client_factory(today=_TODAY)
        _, _, logged_id = self._logged(conn, client)
        body = {"reps": 9, "load": 135, "rir": None}
        del body[missing]
        assert client.put(f"/sets/{logged_id}", json=body).status_code == 422
        assert conn.execute("SELECT COUNT(*) FROM logged_set").fetchone()[0] == 1

    def test_delete_still_voids(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        session_id, _, logged_id = self._logged(conn, client)
        assert client.delete(f"/sets/{logged_id}").status_code == 204
        assert _detail_sets(client, session_id) == []
