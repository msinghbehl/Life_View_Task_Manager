"""Ticket 155: a timed hold counts seconds and asks no effort.

An exercise is timed iff its catalogue `force` is `static` (`is_timed`, a
derived fact, never a column). Seconds live in `reps` (LVTM-0007's integer
rule), and a timed set carries no `rir`: the three writers that take one
refuse it, and every read a client renders a set or a range from says `timed`.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.sources import Source
from core.training.block_review_diff import build_program_diff
from core.training.exercises import get_exercise_or_raise, is_timed
from core.training.programs import create_card, create_program
from core.training.session_backfill import backfill_set
from core.training.session_correction import correct_set
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot

_DAY = date(2026, 3, 2)
_TODAY = date(2030, 1, 1)
_NO_EFFORT_MESSAGE = "timed"


def _exercise(conn: sqlite3.Connection, slug: str, name: str, force: str | None) -> int:
    row = conn.execute(
        "INSERT INTO exercise (slug, name, force, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'body only', 'beginner', '[]', '[]')",
        (slug, name, force),
    )
    conn.commit()
    return row.lastrowid


def _area_id(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _session(conn: sqlite3.Connection, force: str | None, *, rep_lo=30, rep_hi=60) -> tuple[int, int, int, int]:
    """`(exercise_id, program_id, session_id, prescribed_set_id)` for one
    3-set Slot of an exercise with this `force`."""
    exercise_id = _exercise(conn, f"ex-{force}", "Plank" if force == "static" else "Push Up", force)
    program_id = create_program(conn, _area_id(conn), "Core", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Core")
    create_slot(conn, card_id, exercise_id, 3, rep_lo, rep_hi, 0)
    session_id = open_session(conn, program_id, _DAY, source=Source.SCRIPT)
    ps_id = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]["id"]
    return exercise_id, program_id, session_id, ps_id


class TestIsTimed:
    def test_a_static_exercise_is_timed(self, conn):
        row = get_exercise_or_raise(conn, _exercise(conn, "plank", "Plank", "static"))
        assert is_timed(row) is True

    def test_a_push_exercise_is_not(self, conn):
        row = get_exercise_or_raise(conn, _exercise(conn, "side", "Push Up to Side Plank", "push"))
        assert is_timed(row) is False

    def test_an_exercise_with_no_force_is_not(self, conn):
        row = get_exercise_or_raise(conn, _exercise(conn, "untagged", "Untagged", None))
        assert is_timed(row) is False


class TestTheServerRefusesEffortOnATimedSet:
    def test_log_set_refuses_an_rir(self, conn):
        _, _, session_id, ps_id = _session(conn, "static")
        with pytest.raises(ValueError, match=_NO_EFFORT_MESSAGE):
            log_set(conn, session_id, ps_id, 45, 0, source=Source.WEB, rir=2)
        assert session_detail(conn, session_id)["logged_sets"] == 0

    def test_log_set_takes_seconds_with_no_rir(self, conn):
        _, _, session_id, ps_id = _session(conn, "static")
        log_set(conn, session_id, ps_id, 43, 0, source=Source.WEB, rir=None)
        row = conn.execute("SELECT reps, rir FROM logged_set").fetchone()
        assert (row["reps"], row["rir"]) == (43, None)

    def test_a_rep_exercise_still_takes_an_rir(self, conn):
        _, _, session_id, ps_id = _session(conn, "push", rep_lo=8, rep_hi=10)
        log_set(conn, session_id, ps_id, 9, 135, source=Source.WEB, rir=2)
        assert conn.execute("SELECT rir FROM logged_set").fetchone()["rir"] == 2

    def test_backfill_set_refuses_an_rir(self, conn):
        _, _, session_id, ps_id = _session(conn, "static")
        log_set(conn, session_id, ps_id, 40, 0, source=Source.WEB)
        finish_session(conn, session_id, today=_TODAY)
        with pytest.raises(ValueError, match=_NO_EFFORT_MESSAGE):
            backfill_set(conn, session_id, ps_id, 45, 0, rir=1, source=Source.WEB, today=_TODAY)
        assert session_detail(conn, session_id)["logged_sets"] == 1

    def test_correct_set_refuses_an_rir(self, conn):
        _, _, session_id, ps_id = _session(conn, "static")
        set_id = log_set(conn, session_id, ps_id, 40, 0, source=Source.WEB)
        with pytest.raises(ValueError, match=_NO_EFFORT_MESSAGE):
            correct_set(
                conn, session_id, set_id, reps=45, load=0, rir=3, today=_TODAY, source=Source.WEB
            )
        assert conn.execute("SELECT COUNT(*) AS n FROM logged_set").fetchone()["n"] == 1

    def test_correct_set_can_fix_the_seconds(self, conn):
        _, _, session_id, ps_id = _session(conn, "static")
        set_id = log_set(conn, session_id, ps_id, 40, 0, source=Source.WEB)
        new_id = correct_set(
            conn, session_id, set_id, reps=45, load=0, rir=None, today=_TODAY, source=Source.WEB
        )
        assert conn.execute("SELECT reps FROM logged_set WHERE id = ?", (new_id,)).fetchone()["reps"] == 45


class TestHttpRefusesEffortOnATimedSet:
    def test_the_three_writes_answer_400(self, conn, client_factory):
        client = client_factory(today=_TODAY)
        _, _, session_id, ps_id = _session(conn, "static")
        body = {"prescribed_set_id": ps_id, "reps": 45, "load": 0, "rir": 2}
        assert client.post(f"/sessions/{session_id}/sets", json=body).status_code == 400
        first = client.post(f"/sessions/{session_id}/sets", json={**body, "rir": None})
        assert first.status_code == 201
        put = client.put(f"/sets/{first.json()['id']}", json={"reps": 50, "load": 0, "rir": 1})
        assert put.status_code == 400
        client.post(f"/sessions/{session_id}/finish")
        backfill = client.post(f"/sessions/{session_id}/sets/backfill", json=body)
        assert backfill.status_code == 400
        assert conn.execute("SELECT COUNT(*) AS n FROM logged_set").fetchone()["n"] == 1


class TestEveryReadSaysTimed:
    def test_exercise_list_and_detail(self, conn, client_factory):
        client = client_factory(today=_TODAY)
        plank = _exercise(conn, "plank", "Plank", "static")
        push = _exercise(conn, "push-up", "Push Up", "push")
        items = {i["id"]: i for i in client.get("/exercises").json()["items"]}
        assert (items[plank]["timed"], items[push]["timed"]) == (True, False)
        assert client.get(f"/exercises/{plank}").json()["timed"] is True
        assert client.get(f"/exercises/{push}").json()["timed"] is False

    @pytest.mark.parametrize(("force", "expected"), [("static", True), ("push", False)])
    def test_an_open_sessions_prescribed_sets_and_the_today_read(
        self, conn, client_factory, force, expected
    ):
        client = client_factory(today=_DAY)
        _, program_id, session_id, _ = _session(conn, force)
        detail = client.get(f"/sessions/{session_id}").json()
        assert detail["exercises"][0]["prescribed_set"]["timed"] is expected
        today = client.get(f"/sessions/today?program_id={program_id}").json()
        assert today["session"]["exercises"][0]["prescribed_set"]["timed"] is expected

    @pytest.mark.parametrize(("force", "expected"), [("static", True), ("push", False)])
    def test_a_finished_sessions_prescribed_sets(self, conn, client_factory, force, expected):
        client = client_factory(today=_TODAY)
        _, _, session_id, _ = _session(conn, force)
        finish_session(conn, session_id, today=_TODAY)
        detail = client.get(f"/sessions/{session_id}").json()
        assert detail["exercises"][0]["prescribed_set"]["timed"] is expected

    @pytest.mark.parametrize(("force", "expected"), [("static", True), ("push", False)])
    def test_the_previews_slots(self, conn, client_factory, force, expected):
        client = client_factory(today=_DAY)
        exercise_id = _exercise(conn, f"p-{force}", "X", force)
        program_id = create_program(conn, _area_id(conn), "Core", today=date(2020, 1, 1))
        create_slot(conn, create_card(conn, program_id, "Core"), exercise_id, 3, 30, 60, 0)
        preview = client.get(f"/sessions/today?program_id={program_id}").json()
        assert preview["status"] == "preview"
        assert preview["slots"][0]["timed"] is expected


class TestBlockReviewReadsInSeconds:
    @pytest.mark.parametrize(
        ("force", "summary"),
        [
            ("static", "now 0 lb × 8–11 s (Program: 0 lb × 8–10 s)"),
            ("push", "now 0 lb × 8–11 (Program: 0 lb × 8–10)"),
        ],
    )
    def test_a_diff_says_seconds_only_for_a_hold(self, conn, no_calibration_window, force, summary):
        exercise_id = _exercise(conn, f"b-{force}", f"B {force}", force)
        program_id = create_program(conn, _area_id(conn), f"P {force}", today=date(2020, 1, 1))
        create_slot(conn, create_card(conn, program_id, "C"), exercise_id, 3, 8, 10, 0)
        session_id = open_session(conn, program_id, _DAY, source=Source.SCRIPT)
        ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
        for _ in range(3):
            log_set(conn, session_id, ps["id"], 10, 0, source=Source.SCRIPT)
        finish_session(conn, session_id, today=_TODAY)
        entry = build_program_diff(conn, program_id)[0]
        assert (entry["timed"], entry["summary"]) == (force == "static", summary)
