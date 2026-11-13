"""Ticket 149: `POST /sessions/{id}/sets/backfill` adds a set to a finished
Session, `GET /sessions/{id}` reports `logged_at`, and `next_prescription`
reads the added set."""
from __future__ import annotations

import sqlite3
import time
from datetime import date

import pytest

from tests.test_api_140_set_corrections import _detail_sets, _log, _open_session

_TODAY = date(2026, 3, 15)


def _backfill(client, session_id, ps_id, **fields):
    body = {"prescribed_set_id": ps_id, "reps": 10, "load": 135, **fields}
    return client.post(f"/sessions/{session_id}/sets/backfill", json=body)


def _finished(conn: sqlite3.Connection, client) -> tuple[int, int]:
    session_id, ps_id = _open_session(conn, client)
    assert _log(client, session_id, ps_id, rir=1).status_code == 201
    assert client.post(f"/sessions/{session_id}/finish").status_code == 200
    return session_id, ps_id


class TestBackfillRoute:
    def test_adds_a_set_to_a_finished_session_and_stamps_it_after_finishing(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        time.sleep(0.01)
        response = _backfill(client, session_id, ps_id, reps=9, load=140, rir=3)
        assert response.status_code == 201
        detail = client.get(f"/sessions/{session_id}").json()
        sets = detail["exercises"][0]["logged_sets"]
        assert [s["set_no"] for s in sets] == [1, 2]
        assert sets[1]["id"] == response.json()["id"]
        assert (sets[1]["reps"], sets[1]["load"], sets[1]["rir"]) == (9, 140, 3)
        assert sets[0]["logged_at"] <= detail["session"]["finished_at"] < sets[1]["logged_at"]
        assert detail["logged_sets"] == 2

    def test_next_prescription_reads_the_added_set(self, conn: sqlite3.Connection, client_factory):
        """One set at 10 reps leaves the Session short of its range's top; a
        backfilled set at a heavier load is what progression reads next."""
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        before = client.get(f"/sessions/{session_id}/progression").json()
        for _ in range(3):
            assert _backfill(client, session_id, ps_id, reps=12, load=200).status_code == 201
        after = client.get(f"/sessions/{session_id}/progression").json()
        assert after != before
        assert after["exercises"][0]["basis"]["reps"] == [10, 12, 12, 12]

    def test_an_open_session_is_a_400_with_a_reason(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _open_session(conn, client)
        response = _backfill(client, session_id, ps_id)
        assert response.status_code == 400
        assert "not finished" in response.json()["detail"]
        assert _detail_sets(client, session_id) == []

    def test_a_voided_session_is_a_400_with_a_reason(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        assert client.delete(f"/sessions/{session_id}").status_code == 204
        response = _backfill(client, session_id, ps_id)
        assert response.status_code == 400
        assert "voided" in response.json()["detail"]

    def test_a_missing_session_is_a_404(self, client_factory):
        assert _backfill(client_factory(today=_TODAY), 999, 1).status_code == 404

    def test_the_ordinary_log_route_still_refuses_a_finished_session(
        self, conn: sqlite3.Connection, client_factory
    ):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        assert _log(client, session_id, ps_id).status_code == 400

    @pytest.mark.parametrize(
        "fields",
        [{"reps": -1}, {"load": -5}, {"reps": True}, {"load": 1.5}, {"reps": 10.0}, {"rir": 4}, {"rir": True}],
    )
    def test_a_bad_amount_is_a_400_and_writes_nothing(
        self, conn: sqlite3.Connection, client_factory, fields
    ):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        assert _backfill(client, session_id, ps_id, **fields).status_code == 400
        assert len(_detail_sets(client, session_id)) == 1

    @pytest.mark.parametrize("extra", [{"set_no": 5}, {"logged_at": "2026-01-01T00:00:00.000Z"}, {"source": "bot"}])
    def test_an_unknown_key_is_a_422_never_dropped(
        self, conn: sqlite3.Connection, client_factory, extra
    ):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        assert _backfill(client, session_id, ps_id, **extra).status_code == 422
        assert len(_detail_sets(client, session_id)) == 1

    def test_a_missing_amount_is_a_422(self, conn: sqlite3.Connection, client_factory):
        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        response = client.post(
            f"/sessions/{session_id}/sets/backfill", json={"prescribed_set_id": ps_id, "reps": 10}
        )
        assert response.status_code == 422

    def test_routes_on_backfill_with_the_requests_today(
        self, conn: sqlite3.Connection, client_factory, monkeypatch: pytest.MonkeyPatch
    ):
        import core.training.session_backfill as backfill_module

        client = client_factory(today=_TODAY)
        session_id, ps_id = _finished(conn, client)
        captured: dict[str, date] = {}
        monkeypatch.setattr(
            backfill_module, "on_backfill", lambda c, today, repaired_on: captured.update(today=today)
        )
        assert _backfill(client, session_id, ps_id).status_code == 201
        assert captured == {"today": _TODAY}
