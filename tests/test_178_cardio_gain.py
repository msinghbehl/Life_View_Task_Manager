"""Ticket 178 D1: a cardio Gain beats the best Bout of the last 3 weeks.

The bar is the best live Bout of the same Exercise in the 21 days before the
Bout's date, standalone or in a finished, live Session. Best is the longest,
then the farthest (none counts as 0), then the lowest Zone, then the newest
id. A Bout is a Gain when it is at or below the bar's Zone, at least as long,
and either longer or, both having a distance, farther. No bar, no Gain."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.sources import Source
from core.training.bout_reads import standalone_bouts_since
from core.training.bouts import log_bout, log_standalone_bout, void_bout
from core.training.cardio_gain import Effort, bar_before, finished_cardio_gains, is_cardio_gain
from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot

DAY = date(2026, 3, 2)
TODAY = DAY + timedelta(days=60)
BAR = Effort(duration_s=1800, distance_m=8000, zone=2)


class TestIsCardioGain:
    def test_no_bar_is_no_gain(self):
        assert is_cardio_gain(Effort(9999, 99999, 1), None) is False

    def test_longer_at_the_same_zone_is_a_gain(self):
        assert is_cardio_gain(Effort(1801, None, 2), BAR) is True

    def test_longer_at_a_lower_zone_is_a_gain(self):
        assert is_cardio_gain(Effort(1801, None, 1), BAR) is True

    def test_longer_above_the_bars_zone_is_no_gain(self):
        assert is_cardio_gain(Effort(3600, 20000, 3), BAR) is False

    def test_shorter_is_no_gain_however_far(self):
        assert is_cardio_gain(Effort(1799, 20000, 2), BAR) is False

    def test_as_long_and_farther_is_a_gain(self):
        assert is_cardio_gain(Effort(1800, 8001, 2), BAR) is True

    def test_as_long_and_as_far_is_no_gain(self):
        assert is_cardio_gain(Effort(1800, 8000, 2), BAR) is False

    def test_as_long_with_no_distance_is_no_gain(self):
        assert is_cardio_gain(Effort(1800, None, 1), BAR) is False

    def test_as_long_against_a_bar_with_no_distance_is_no_gain(self):
        assert is_cardio_gain(Effort(1800, 9000, 2), Effort(1800, None, 2)) is False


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
    """One Card: a bench Slot and a bike Slot."""
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    program = create_program(conn, area, "P", today=date(2020, 1, 1))
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    bike = _exercise(conn, "bike")
    create_cardio_slot(conn, card, bike, 20, 30, 2)
    return program, bike


def _session(conn, program, n, bouts, *, finish=True):
    """A Session on day `n` with `bouts` of (seconds, zone, metres)."""
    on = DAY + timedelta(days=n)
    session = open_session(conn, program, on, source=Source.SCRIPT)
    pb = conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)).fetchone()["id"]
    for seconds, zone, metres in bouts:
        log_bout(conn, session, pb, seconds, zone, distance_m=metres, source=Source.WEB)
    if finish:
        finish_session(conn, session, today=on)
    return session


def _alone(conn, bike, n, seconds, zone, metres=None):
    return log_standalone_bout(conn, bike, DAY + timedelta(days=n), seconds, zone,
                               distance_m=metres, source=Source.WEB, today=TODAY)


class TestTheBar:
    def test_the_bar_is_the_longest_bout_of_the_last_21_days(self, conn, gym):
        program, bike = gym
        _alone(conn, bike, 0, 3000, 2)
        _session(conn, program, 5, [(1800, 2, None)])
        _alone(conn, bike, 10, 2400, 1)
        assert bar_before(conn, bike, DAY + timedelta(days=20)) == Effort(3000, None, 2)
        assert bar_before(conn, bike, DAY + timedelta(days=22)) == Effort(2400, None, 1)

    def test_its_own_day_is_outside_the_bar(self, conn, gym):
        _, bike = gym
        _alone(conn, bike, 3, 3000, 2)
        assert bar_before(conn, bike, DAY + timedelta(days=3)) is None

    def test_distance_breaks_a_duration_tie_and_none_counts_as_zero(self, conn, gym):
        _, bike = gym
        _alone(conn, bike, 0, 1800, 1)
        _alone(conn, bike, 1, 1800, 3, 5000)
        _alone(conn, bike, 2, 1800, 2, 4000)
        assert bar_before(conn, bike, DAY + timedelta(days=5)) == Effort(1800, 5000, 3)

    def test_the_lower_zone_breaks_a_duration_and_distance_tie(self, conn, gym):
        _, bike = gym
        _alone(conn, bike, 0, 1800, 3, 5000)
        _alone(conn, bike, 1, 1800, 2, 5000)
        _alone(conn, bike, 2, 1800, 4, 5000)
        assert bar_before(conn, bike, DAY + timedelta(days=5)) == Effort(1800, 5000, 2)

    def test_a_voided_bout_an_open_session_and_a_voided_session_never_set_it(self, conn, gym):
        program, bike = gym
        void_bout(conn, _alone(conn, bike, 0, 9000, 2), today=TODAY)
        void_session(conn, _session(conn, program, 1, [(8000, 2, None)]), today=TODAY)
        _session(conn, program, 2, [(7000, 2, None)], finish=False)
        assert bar_before(conn, bike, DAY + timedelta(days=5)) is None

    def test_another_exercise_never_sets_it(self, conn, gym):
        _, bike = gym
        _alone(conn, _exercise(conn, "rower"), 0, 9000, 1)
        assert bar_before(conn, bike, DAY + timedelta(days=5)) is None


class TestTheReceipt:
    def test_a_longer_session_bout_is_a_gain_on_the_receipt(self, conn, gym):
        program, bike = gym
        _alone(conn, bike, 0, 1800, 2)
        session = _session(conn, program, 3, [(1500, 2, None), (2100, 2, 6000)])
        assert finished_cardio_gains(conn, session) == [{
            "exercise_id": bike, "name": "Bike", "duration_s": 2100, "distance_m": 6000, "zone": 2,
        }]

    def test_a_first_session_has_no_bar_and_no_gain(self, conn, gym):
        program, _ = gym
        session = _session(conn, program, 0, [(3000, 1, None)])
        assert finished_cardio_gains(conn, session) == []

    def test_a_voided_bout_is_never_the_gain(self, conn, gym):
        program, bike = gym
        _alone(conn, bike, 0, 1800, 2)
        session = _session(conn, program, 3, [(2400, 2, None)], finish=False)
        void_bout(conn, conn.execute("SELECT id FROM bout WHERE session_id = ?", (session,))
                  .fetchone()["id"], today=TODAY)
        finish_session(conn, session, today=TODAY)
        assert finished_cardio_gains(conn, session) == []


class TestRecentCardio:
    def test_each_standalone_bout_says_whether_it_was_a_gain(self, conn, gym):
        _, bike = gym
        _alone(conn, bike, 0, 1800, 2)
        _alone(conn, bike, 1, 1700, 2)
        _alone(conn, bike, 2, 1900, 2)
        _alone(conn, bike, 3, 2400, 3)
        rows = standalone_bouts_since(conn, DAY)
        assert [(r["duration_s"], r["gain"]) for r in rows] == [
            (2400, False), (1900, True), (1700, False), (1800, False),
        ]
