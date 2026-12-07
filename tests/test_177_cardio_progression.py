"""Ticket 177 D1/D2: the next cardio range, LVTM-0033's twin.

The top is reached when a live Bout against the last finished Session's
`prescribed_bout` lasts `min_hi` minutes at or below its Zone. Then the range
moves up by the Slot's increment (NULL is 5, 0 is an interval that holds).
Otherwise it holds at that Session's frozen range."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.sources import Source
from core.training.bouts import log_bout, void_bout
from core.training.cardio_progression import (
    cardio_progress_for_slot,
    next_cardio_prescription,
    session_cardio_verdicts,
)
from core.training.cardio_slots import create_cardio_slot, edit_cardio_slot
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot

DAY = date(2026, 3, 2)


def _exercise(conn: sqlite3.Connection, slug: str, kind: str = "cardio") -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.title(), kind),
    ).lastrowid
    conn.commit()
    return eid


@pytest.fixture
def gym(conn: sqlite3.Connection):
    """One Card: a bench Slot and a bike Slot of Zone 2, 25-35 min."""
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    return program, card, _exercise(conn, "bike")


def _slot(conn, slot_id):
    return conn.execute("SELECT * FROM cardio_slot WHERE id = ?", (slot_id,)).fetchone()


def _frozen(conn, session_id):
    row = conn.execute(
        "SELECT id, min_lo, min_hi, zone FROM prescribed_bout WHERE session_id = ?", (session_id,)
    ).fetchone()
    return row


def _play(conn, program, n, bouts=(), *, finish=True):
    """Open the `n`th Session, log `bouts` of (minutes, zone), and finish it."""
    session = open_session(conn, program, DAY + timedelta(days=n), source=Source.SCRIPT)
    pb = _frozen(conn, session)["id"]
    ids = [log_bout(conn, session, pb, int(minutes * 60), zone, source=Source.WEB)
           for minutes, zone in bouts]
    if finish:
        finish_session(conn, session, today=DAY + timedelta(days=n))
    return session, ids


def _next(conn, slot_id):
    return next_cardio_prescription(conn, _slot(conn, slot_id))


def _status(conn, slot_id):
    return cardio_progress_for_slot(conn, _slot(conn, slot_id))["status"]


class TestTheVerdict:
    def test_a_slot_never_logged_opens_at_its_own_values(self, conn, gym):
        _, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        assert _next(conn, slot) == {"min_lo": 25, "min_hi": 35, "zone": 2}
        assert _status(conn, slot) == "no_bout"

    @pytest.mark.parametrize("minutes, zone", [(35, 2), (40, 2), (35, 1)])
    def test_the_top_in_zone_or_below_progresses_by_the_default_5(self, conn, gym, minutes, zone):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(minutes, zone)])
        assert _status(conn, slot) == "progress"
        assert _next(conn, slot) == {"min_lo": 30, "min_hi": 40, "zone": 2}

    def test_above_the_zone_holds_even_when_long_enough(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(40, 3)])
        assert _status(conn, slot) == "above_zone"
        assert _next(conn, slot) == {"min_lo": 25, "min_hi": 35, "zone": 2}

    def test_short_of_the_top_holds(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(34.99, 2)])
        assert _status(conn, slot) == "hold"
        assert _next(conn, slot) == {"min_lo": 25, "min_hi": 35, "zone": 2}

    def test_a_finished_session_with_no_bout_holds(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0)
        assert _status(conn, slot) == "no_bout"
        assert _next(conn, slot) == {"min_lo": 25, "min_hi": 35, "zone": 2}

    def test_any_one_bout_at_the_top_is_enough(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(10, 2), (35, 2), (5, 4)])
        assert _next(conn, slot)["min_lo"] == 30

    def test_an_increment_of_0_is_an_interval_that_always_holds(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 20, 20, 4, increment=0)
        _play(conn, program, 0, [(25, 4)])
        result = cardio_progress_for_slot(conn, _slot(conn, slot))
        assert (result["status"], result["interval"]) == ("hold", True)
        assert _next(conn, slot) == {"min_lo": 20, "min_hi": 20, "zone": 4}

    def test_a_set_increment_is_used(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2, increment=3)
        _play(conn, program, 0, [(35, 2)])
        assert _next(conn, slot) == {"min_lo": 28, "min_hi": 38, "zone": 2}


class TestWhichSessionIsRead:
    def test_progress_builds_on_the_frozen_range_and_the_freeze_writes_it(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(35, 2)])
        second, _ = _play(conn, program, 1, [(40, 2)])
        frozen = _frozen(conn, second)
        assert (frozen["min_lo"], frozen["min_hi"], frozen["zone"]) == (30, 40, 2)
        assert _next(conn, slot) == {"min_lo": 35, "min_hi": 45, "zone": 2}

    def test_an_increment_edit_keeps_the_history_and_applies_to_the_frozen_range(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(35, 2)])
        _play(conn, program, 1, [(40, 2)])
        edit_cardio_slot(conn, slot, increment=10)
        assert _next(conn, slot) == {"min_lo": 40, "min_hi": 50, "zone": 2}

    def test_a_hand_edit_of_the_range_reseeds(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(35, 2)])
        edit_cardio_slot(conn, slot, min_lo=20)
        assert _next(conn, slot) == {"min_lo": 20, "min_hi": 35, "zone": 2}
        assert _status(conn, slot) == "no_bout"

    def test_a_voided_session_is_ignored(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        session, _ = _play(conn, program, 0, [(35, 2)])
        void_session(conn, session, today=DAY)
        assert _next(conn, slot) == {"min_lo": 25, "min_hi": 35, "zone": 2}

    def test_a_voided_bout_is_ignored(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _, (bout,) = _play(conn, program, 0, [(35, 2)])
        void_bout(conn, bout, today=DAY)
        assert _status(conn, slot) == "no_bout"
        assert _next(conn, slot)["min_lo"] == 25

    def test_an_open_session_is_not_read(self, conn, gym):
        program, card, bike = gym
        slot = create_cardio_slot(conn, card, bike, 25, 35, 2)
        _play(conn, program, 0, [(35, 2)], finish=False)
        assert _next(conn, slot)["min_lo"] == 25

    def test_another_cards_history_is_its_own(self, conn, gym):
        program, card, bike = gym
        create_cardio_slot(conn, card, bike, 25, 35, 2)
        other = create_card(conn, program, "B")
        create_slot(conn, other, _exercise(conn, "row", "strength"), 3, 8, 12, 1000)
        theirs = create_cardio_slot(conn, other, bike, 25, 35, 2)
        _play(conn, program, 0, [(35, 2)])
        assert _next(conn, theirs)["min_lo"] == 25


def test_the_receipt_names_each_verdict_and_the_next_range(conn, gym):
    program, card, bike = gym
    rower = _exercise(conn, "rower")
    create_cardio_slot(conn, card, bike, 25, 35, 2)
    create_cardio_slot(conn, card, rower, 20, 20, 4, increment=0)
    session = open_session(conn, program, DAY, source=Source.SCRIPT)
    pbs = conn.execute(
        "SELECT id FROM prescribed_bout WHERE session_id = ? ORDER BY position", (session,)
    ).fetchall()
    log_bout(conn, session, pbs[0]["id"], 35 * 60, 2, source=Source.WEB)
    log_bout(conn, session, pbs[1]["id"], 20 * 60, 5, source=Source.WEB)
    finish_session(conn, session, today=DAY)
    assert session_cardio_verdicts(conn, session) == [
        {"exercise_id": bike, "exercise_name": "Bike", "status": "progress", "interval": False,
         "min_lo": 30, "min_hi": 40, "zone": 2},
        {"exercise_id": rower, "exercise_name": "Rower", "status": "above_zone", "interval": True,
         "min_lo": 20, "min_hi": 20, "zone": 4},
    ]
