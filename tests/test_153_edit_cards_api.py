"""Ticket 153: the Card editor's routes. `GET /programs/{id}/next` reads every
live Slot as the next Session opens it; `PATCH /slots/{id}` keeps 129 D1's
floor, so an edit made while a Session is open beats that Session's result
(D4, amended); a second live Slot of one exercise, or emptying a Card, is a
409 (D5, D6)."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, get_slot_or_raise

TODAY = date(2026, 2, 1)

pytestmark = pytest.mark.usefixtures("no_calibration_window")


def _exercise(conn: sqlite3.Connection, slug: str, *, equipment: str = "barbell", force=None) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, force, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), force, equipment),
    )
    conn.commit()
    return cursor.lastrowid


@pytest.fixture
def gym(conn: sqlite3.Connection, client_factory) -> dict:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "Full Body", today=date(2020, 1, 1))
    a = create_card(conn, program, "Card A")
    b = create_card(conn, program, "Card B")
    ids = {
        "squat": _exercise(conn, "squat"),
        "curl": _exercise(conn, "dumbbell_curl"),
        "plank": _exercise(conn, "plank", equipment="body only", force="static"),
        "row": _exercise(conn, "row"),
    }
    slots = {
        "squat": create_slot(conn, a, ids["squat"], 3, 8, 10, 1000),
        "curl": create_slot(conn, b, ids["curl"], 2, 8, 10, 450),
        "plank": create_slot(conn, b, ids["plank"], 2, 30, 60, 0),
    }
    return {"client": client_factory(today=TODAY), "program": program, "a": a, "b": b,
            "ids": ids, "slots": slots, "conn": conn}


def _run(conn, program_id, on: date, reps: int, *, rir: int = 3, finish: bool = True) -> int:
    """Open the ring's next Session and log every prescribed set at `reps`."""
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    for block in session_detail(conn, session_id)["exercises"]:
        ps = block["prescribed_set"]
        for _ in range(ps["target_sets"]):
            log_set(conn, session_id, ps["id"], reps if ps["rep_lo"] < 30 else 45, ps["load"],
                    source=Source.SCRIPT, rir=None if ps["rep_lo"] >= 30 else rir)
    if finish:
        finish_session(conn, session_id, today=TODAY)
    return session_id


def _next(gym: dict) -> dict:
    response = gym["client"].get(f"/programs/{gym['program']}/next")
    assert response.status_code == 200
    return response.json()


def _slot(body: dict, slot_id: int) -> dict:
    return next(s for c in body["cards"] for s in c["slots"] if s["id"] == slot_id)


class TestProgramNext:
    def test_cards_and_slots_in_order(self, gym):
        body = _next(gym)
        assert [c["name"] for c in body["cards"]] == ["Card A", "Card B"]
        assert [s["exercise_name"] for s in body["cards"][1]["slots"]] == ["Dumbbell Curl", "Plank"]

    def test_a_reorder_moves_the_rows(self, gym):
        b = gym["slots"]
        response = gym["client"].put(f"/cards/{gym['b']}/slots/order", json={"slot_ids": [b["plank"], b["curl"]]})
        assert response.status_code == 200
        assert [s["id"] for s in _next(gym)["cards"][1]["slots"]] == [b["plank"], b["curl"]]

    def test_each_slot_reads_where_the_next_session_opens(self, gym):
        """Card A's squat earned a jump (all sets at rep_hi, 3+ left): the row
        says 110 lb, not the Slot's stored 100."""
        _run(gym["conn"], gym["program"], date(2026, 1, 5), 10)
        squat = _slot(_next(gym), gym["slots"]["squat"])
        assert (squat["target_sets"], squat["rep_lo"], squat["rep_hi"], squat["load"]) == (3, 8, 10, 1100)
        assert get_slot_or_raise(gym["conn"], gym["slots"]["squat"])["load"] == 1000

    def test_a_hold_is_timed_and_bodyweight(self, gym):
        body = _next(gym)
        plank, curl = _slot(body, gym["slots"]["plank"]), _slot(body, gym["slots"]["curl"])
        assert (plank["timed"], plank["bodyweight"]) == (True, True)
        assert (curl["timed"], curl["bodyweight"]) == (False, False)

    def test_it_says_when_a_session_is_open(self, gym):
        assert _next(gym)["session_open"] is False
        _run(gym["conn"], gym["program"], date(2026, 1, 5), 10, finish=False)
        assert _next(gym)["session_open"] is True

    def test_an_unknown_program_is_a_404(self, gym):
        assert gym["client"].get("/programs/999999/next").status_code == 404

    def test_a_removed_slot_is_not_listed(self, gym):
        assert gym["client"].delete(f"/slots/{gym['slots']['plank']}").status_code == 204
        assert [s["id"] for s in _next(gym)["cards"][1]["slots"]] == [gym["slots"]["curl"]]


class TestAnEditBeatsTheOpenSession:
    """D4 (amended): 129 D1's floor. Card B opens with the curl at 8-10 @ 45;
    the edit makes it 10-12, the Session then finishes at the old range's top
    with 3+ left. Counting that Session would open the next at 8-10 @ 55."""

    def test_the_next_session_after_it_opens_at_the_edit(self, gym):
        conn, curl = gym["conn"], gym["slots"]["curl"]
        _run(conn, gym["program"], date(2026, 1, 5), 10)  # Card A
        session_id = _run(conn, gym["program"], date(2026, 1, 7), 10, finish=False)  # Card B, open
        response = gym["client"].patch(
            f"/slots/{curl}", json={"target_sets": 2, "rep_lo": 10, "rep_hi": 12, "load": 450}
        )
        assert response.status_code == 200
        finish_session(conn, session_id, today=TODAY)
        row = _slot(_next(gym), curl)
        assert (row["target_sets"], row["rep_lo"], row["rep_hi"], row["load"]) == (2, 10, 12, 450)

    def test_the_open_sessions_frozen_sets_never_move(self, gym):
        conn = gym["conn"]
        session_id = _run(conn, gym["program"], date(2026, 1, 5), 10, finish=False)
        before = [tuple(r) for r in conn.execute("SELECT * FROM prescribed_set WHERE session_id = ?", (session_id,))]
        gym["client"].patch(f"/slots/{gym['slots']['squat']}", json={"rep_lo": 5, "rep_hi": 6, "load": 1200})
        after = [tuple(r) for r in conn.execute("SELECT * FROM prescribed_set WHERE session_id = ?", (session_id,))]
        assert after == before


class TestTheWeightIsSentAsShown:
    """D3: a prescription write re-seeds, so the next Session opens at what
    was sent. After an earn the row says 110 lb; the page sends it back."""

    def test_sending_the_shown_load_keeps_it(self, gym):
        _run(gym["conn"], gym["program"], date(2026, 1, 5), 10)
        squat = gym["slots"]["squat"]
        gym["client"].patch(f"/slots/{squat}", json={"target_sets": 3, "rep_lo": 10, "rep_hi": 12, "load": 1100})
        assert _slot(_next(gym), squat)["load"] == 1100

    def test_a_range_alone_falls_back_to_the_slots_stored_load(self, gym):
        _run(gym["conn"], gym["program"], date(2026, 1, 5), 10)
        squat = gym["slots"]["squat"]
        gym["client"].patch(f"/slots/{squat}", json={"rep_lo": 10, "rep_hi": 12})
        assert _slot(_next(gym), squat)["load"] == 1000


class TestConflictsAre409:
    def test_a_second_slot_of_one_exercise_on_create(self, gym):
        response = gym["client"].post(
            f"/cards/{gym['b']}/slots",
            json={"exercise_id": gym["ids"]["curl"], "target_sets": 2, "rep_lo": 8, "rep_hi": 10, "load": 0},
        )
        assert response.status_code == 409
        assert "already" in response.json()["detail"]

    def test_a_second_slot_of_one_exercise_on_edit(self, gym):
        response = gym["client"].patch(f"/slots/{gym['slots']['plank']}", json={"exercise_id": gym["ids"]["curl"]})
        assert response.status_code == 409
        assert get_slot_or_raise(gym["conn"], gym["slots"]["plank"])["exercise_id"] == gym["ids"]["plank"]

    def test_removing_a_cards_last_slot(self, gym):
        response = gym["client"].delete(f"/slots/{gym['slots']['squat']}")
        assert response.status_code == 409
        assert get_slot_or_raise(gym["conn"], gym["slots"]["squat"])["deleted_at"] is None

    def test_an_exercise_change_starts_over(self, gym):
        """150's swap shape, sent by the page: load 0 and no increment."""
        curl = gym["slots"]["curl"]
        response = gym["client"].patch(
            f"/slots/{curl}",
            json={"exercise_id": gym["ids"]["row"], "target_sets": 2, "rep_lo": 8, "rep_hi": 10,
                  "load": 0, "increment": None},
        )
        assert response.status_code == 200
        row = get_slot_or_raise(gym["conn"], curl)
        assert (row["exercise_id"], row["load"], row["increment"]) == (gym["ids"]["row"], 0, None)
