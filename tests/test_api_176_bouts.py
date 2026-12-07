"""Ticket 176 D1/D3/D4/D5: the Bout routes. A Session-bound Bout is logged
into an open Session and backfilled into a finished one; a standalone Bout
has neither; both are voided and corrected through `/bouts/{id}`. Session
detail carries each `prescribed_bout` with its live Bouts."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training.bouts import log_standalone_bout
from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

TODAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str) -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.replace("-", " ").title(), kind),
    ).lastrowid
    conn.commit()
    return eid


@pytest.fixture
def gym(conn: sqlite3.Connection, client_factory) -> dict:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    bench = _exercise(conn, "bench", "strength")
    bike = _exercise(conn, "stationary-bike", "cardio")
    create_slot(conn, card, bench, 3, 8, 12, 1350)
    create_cardio_slot(conn, card, bike, 25, 35, 2, notes="easy spin")
    session = open_session(conn, program, TODAY, source=Source.SCRIPT)
    prescribed = conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)).fetchone()["id"]
    return {"client": client_factory(today=TODAY), "conn": conn, "session": session,
            "prescribed": prescribed, "bench": bench, "bike": bike}


def _bout(conn: sqlite3.Connection, bout_id: int) -> sqlite3.Row:
    return conn.execute("SELECT * FROM bout WHERE id = ?", (bout_id,)).fetchone()


def _log(gym: dict, **body) -> object:
    payload = {"prescribed_bout_id": gym["prescribed"], "duration_s": 1925, "zone": 2, **body}
    return gym["client"].post(f"/sessions/{gym['session']}/bouts", json=payload)


def _standalone(gym: dict, **body) -> object:
    payload = {"exercise_id": gym["bike"], "performed_on": "2026-02-28", "duration_s": 1800, "zone": 2, **body}
    return gym["client"].post("/bouts", json=payload)


class TestLogInASession:
    def test_writes_the_bout(self, gym):
        response = _log(gym, distance_m=5400, avg_hr=141)
        assert response.status_code == 201
        row = _bout(gym["conn"], response.json()["id"])
        assert (row["session_id"], row["prescribed_bout_id"], row["exercise_id"], row["performed_on"],
                row["duration_s"], row["distance_m"], row["zone"], row["avg_hr"], row["source"]) == (
            gym["session"], gym["prescribed"], gym["bike"], "2026-03-02", 1925, 5400, 2, 141, "web")

    @pytest.mark.parametrize("body", [{"duration_s": 0}, {"duration_s": -60}, {"zone": 0},
                                      {"distance_m": 0}, {"avg_hr": 300}, {"duration_s": True}])
    def test_a_bad_measure_is_a_400(self, gym, body):
        assert _log(gym, **body).status_code == 400

    def test_a_finished_session_takes_a_backfill_not_a_log(self, gym):
        finish_session(gym["conn"], gym["session"], today=TODAY)
        assert _log(gym).status_code == 400

    def test_a_missing_session_is_a_404(self, gym):
        response = gym["client"].post("/sessions/999/bouts", json={
            "prescribed_bout_id": gym["prescribed"], "duration_s": 60, "zone": 2})
        assert response.status_code == 404

    def test_an_unknown_key_is_a_422(self, gym):
        assert _log(gym, rir=2).status_code == 422


class TestBackfill:
    def _backfill(self, gym: dict) -> object:
        return gym["client"].post(f"/sessions/{gym['session']}/bouts/backfill", json={
            "prescribed_bout_id": gym["prescribed"], "duration_s": 1500, "zone": 3, "distance_m": None})

    def test_adds_a_bout_to_a_finished_session(self, gym):
        finish_session(gym["conn"], gym["session"], today=TODAY)
        response = self._backfill(gym)
        assert response.status_code == 201
        assert (_bout(gym["conn"], response.json()["id"])["duration_s"]) == 1500

    def test_an_open_session_is_refused(self, gym):
        response = self._backfill(gym)
        assert response.status_code == 400 and "log the bout normally" in response.json()["detail"]


class TestSessionDetail:
    def test_carries_each_prescribed_bout_with_its_live_bouts(self, gym):
        kept = _log(gym, distance_m=5400).json()["id"]
        voided = _log(gym, duration_s=60).json()["id"]
        gym["client"].delete(f"/bouts/{voided}")
        [block] = gym["client"].get(f"/sessions/{gym['session']}").json()["bouts"]
        want = {"id": gym["prescribed"], "exercise_id": gym["bike"], "exercise_name": "Stationary Bike",
                "min_lo": 25, "min_hi": 35, "zone": 2, "notes": "easy spin"}
        assert {key: block["prescribed_bout"][key] for key in want} == want
        assert [(b["id"], b["duration_s"], b["distance_m"]) for b in block["bouts"]] == [(kept, 1925, 5400)]

    def test_today_serves_the_same_bouts_for_the_open_session(self, gym):
        _log(gym)
        body = gym["client"].get("/sessions/today?program_id=1").json()
        assert body["status"] == "open"
        assert [b["duration_s"] for b in body["session"]["bouts"][0]["bouts"]] == [1925]

    def test_a_finished_session_shows_its_bouts(self, gym):
        _log(gym)
        finish_session(gym["conn"], gym["session"], today=TODAY)
        [block] = gym["client"].get(f"/sessions/{gym['session']}").json()["bouts"]
        assert [b["duration_s"] for b in block["bouts"]] == [1925]


class TestStandalone:
    def test_writes_a_bout_with_no_session(self, gym):
        response = _standalone(gym, distance_m=5000)
        assert response.status_code == 201
        row = _bout(gym["conn"], response.json()["id"])
        assert (row["session_id"], row["prescribed_bout_id"], row["performed_on"], row["duration_s"],
                row["distance_m"], row["source"]) == (None, None, "2026-02-28", 1800, 5000, "web")

    def test_today_is_allowed_and_tomorrow_is_refused(self, gym):
        assert _standalone(gym, performed_on="2026-03-02").status_code == 201
        refused = _standalone(gym, performed_on="2026-03-03")
        assert refused.status_code == 400 and "future" in refused.json()["detail"]

    def test_a_strength_exercise_is_refused(self, gym):
        assert _standalone(gym, exercise_id=gym["bench"]).status_code == 400

    @pytest.mark.parametrize("body", [{"duration_s": 0}, {"performed_on": "yesterday"}, {"zone": 9}])
    def test_a_bad_value_is_a_400(self, gym, body):
        assert _standalone(gym, **body).status_code == 400

    def test_no_habit_moves(self, gym):
        before = gym["conn"].execute("SELECT count(*) FROM habit_completion").fetchone()[0]
        _standalone(gym)
        assert gym["conn"].execute("SELECT count(*) FROM habit_completion").fetchone()[0] == before


class TestRecent:
    def test_lists_live_standalone_bouts_since_a_date_newest_first(self, gym):
        conn = gym["conn"]
        _log(gym)
        old = log_standalone_bout(conn, gym["bike"], date(2026, 2, 1), 600, 2, source=Source.WEB, today=TODAY)
        first = log_standalone_bout(conn, gym["bike"], date(2026, 2, 20), 900, 2, source=Source.WEB, today=TODAY)
        second = log_standalone_bout(conn, gym["bike"], date(2026, 2, 25), 1200, 3, avg_hr=150,
                                     source=Source.WEB, today=TODAY)
        voided = log_standalone_bout(conn, gym["bike"], date(2026, 2, 26), 300, 2, source=Source.WEB, today=TODAY)
        gym["client"].delete(f"/bouts/{voided}")
        body = gym["client"].get("/bouts?since=2026-02-17").json()
        assert [(b["id"], b["exercise_name"], b["performed_on"]) for b in body] == [
            (second, "Stationary Bike", "2026-02-25"), (first, "Stationary Bike", "2026-02-20")]
        assert old not in [b["id"] for b in body]

    def test_a_bad_since_is_a_400(self, gym):
        assert gym["client"].get("/bouts?since=soon").status_code == 400


class TestCorrectAndVoid:
    def test_put_corrects_in_place(self, gym):
        bout = _log(gym, distance_m=5400).json()["id"]
        response = gym["client"].put(f"/bouts/{bout}", json={
            "duration_s": 2000, "zone": 3, "distance_m": None, "avg_hr": 145})
        assert response.status_code == 200
        row = _bout(gym["conn"], bout)
        assert (row["duration_s"], row["zone"], row["distance_m"], row["avg_hr"]) == (2000, 3, None, 145)

    def test_put_that_changes_nothing_is_refused(self, gym):
        bout = _log(gym).json()["id"]
        response = gym["client"].put(f"/bouts/{bout}", json={
            "duration_s": 1925, "zone": 2, "distance_m": None, "avg_hr": None})
        assert response.status_code == 400 and "change nothing" in response.json()["detail"]

    def test_put_needs_all_four_and_nothing_else(self, gym):
        bout = _log(gym).json()["id"]
        assert gym["client"].put(f"/bouts/{bout}", json={"duration_s": 2000}).status_code == 422
        assert gym["client"].put(f"/bouts/{bout}", json={
            "duration_s": 2000, "zone": 2, "distance_m": None, "avg_hr": None, "rir": 1}).status_code == 422

    def test_a_finished_sessions_bout_is_corrected(self, gym):
        bout = _log(gym).json()["id"]
        finish_session(gym["conn"], gym["session"], today=TODAY)
        assert gym["client"].put(f"/bouts/{bout}", json={
            "duration_s": 1800, "zone": 2, "distance_m": None, "avg_hr": None}).status_code == 200

    def test_delete_voids_once(self, gym):
        bout = _standalone(gym).json()["id"]
        assert gym["client"].delete(f"/bouts/{bout}").status_code == 204
        assert _bout(gym["conn"], bout)["voided_at"] is not None
        assert gym["client"].delete(f"/bouts/{bout}").status_code == 400

    def test_a_missing_bout_is_a_404(self, gym):
        assert gym["client"].delete("/bouts/999").status_code == 404
        assert gym["client"].put("/bouts/999", json={
            "duration_s": 60, "zone": 2, "distance_m": None, "avg_hr": None}).status_code == 404
