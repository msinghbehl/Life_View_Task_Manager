"""Ticket 178 D3: the cardio Coverage row.

Logged: weekly minutes in the window, from live Bouts in finished, live
Sessions of the Program plus standalone Bouts, Zones 4-5 counted twice.
Audit: the planned weekly minutes, each cardio Slot's `min_lo` times its
Card's weekly frequency, Zone 4+ twice. The band is WHO 2020's 150-300, and
classifies with the muscles' words."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

import pytest

from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.bouts import log_bout, log_standalone_bout, void_bout
from core.training.cardio_coverage import (
    CARDIO_BAND_SOURCE,
    audit_cardio,
    audit_logged_cardio,
    get_cardio_band,
    logged_cardio_minutes,
    planned_cardio_minutes,
    reset_cardio_band,
    set_cardio_band,
)
from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot

TODAY = date(2026, 3, 20)


@pytest.fixture(autouse=True)
def _clean_band():
    reset_cardio_band()
    yield
    reset_cardio_band()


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
    """Two Cards on a 3x/week Habit, so each Card runs 3/2 times a week."""
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    habit = create_habit(conn, area, "Gym", ScheduleKind.N_PER_WEEK, date(2020, 1, 1), n_per_week=3)
    program = create_program(conn, area, "P", today=date(2020, 1, 1), habit_id=habit)
    cards = [create_card(conn, program, name) for name in ("A", "B")]
    bench = _exercise(conn, "bench", "strength")
    for card in cards:
        create_slot(conn, card, bench, 3, 8, 12, 1350)
    return program, cards, _exercise(conn, "bike")


def _session(conn, program, on, bouts, *, finish=True):
    session = open_session(conn, program, on, source=Source.SCRIPT)
    pb = conn.execute("SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)).fetchone()["id"]
    ids = [log_bout(conn, session, pb, s, z, source=Source.WEB) for s, z in bouts]
    if finish:
        finish_session(conn, session, today=on)
    return session, ids


class TestLogged:
    def test_zones_4_and_5_count_twice_and_standalone_bouts_count(self, conn, gym):
        program, cards, bike = gym
        for card in cards:
            create_cardio_slot(conn, card, bike, 20, 30, 2)
        _session(conn, program, TODAY - timedelta(days=1), [(1800, 2), (600, 4)])
        log_standalone_bout(conn, bike, TODAY, 630, 5, source=Source.WEB, today=TODAY)
        assert logged_cardio_minutes(conn, program, window="7d", today=TODAY) == (
            30 + 2 * 10 + 2 * Fraction(630, 60)
        )

    def test_a_voided_bout_a_voided_session_and_an_open_session_never_count(self, conn, gym):
        program, cards, bike = gym
        for card in cards:
            create_cardio_slot(conn, card, bike, 20, 30, 2)
        _, (bout,) = _session(conn, program, TODAY - timedelta(days=3), [(1200, 2)])
        void_bout(conn, bout, today=TODAY)
        voided, _ = _session(conn, program, TODAY - timedelta(days=2), [(1200, 2)])
        void_session(conn, voided, today=TODAY)
        _session(conn, program, TODAY, [(1200, 2)], finish=False)
        assert logged_cardio_minutes(conn, program, window="7d", today=TODAY) == 0

    def test_another_programs_session_never_counts(self, conn, gym):
        program, _, bike = gym
        area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
        other = create_program(conn, area, "Other", today=date(2020, 1, 1))
        card = create_card(conn, other, "X")
        create_slot(conn, card, _exercise(conn, "row", "strength"), 3, 8, 12, 1000)
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        _session(conn, other, TODAY, [(1800, 2)])
        assert logged_cardio_minutes(conn, program, window="7d", today=TODAY) == 0

    def test_30d_is_a_weekly_figure(self, conn, gym):
        program, _, bike = gym
        for days_ago in (0, 10, 20):
            log_standalone_bout(conn, bike, TODAY - timedelta(days=days_ago), 3000, 2,
                                source=Source.WEB, today=TODAY)
        log_standalone_bout(conn, bike, TODAY - timedelta(days=30), 3000, 2,
                            source=Source.WEB, today=TODAY)
        assert logged_cardio_minutes(conn, program, window="30d", today=TODAY) == Fraction(150 * 7, 30)
        assert logged_cardio_minutes(conn, program, window="7d", today=TODAY) == 50

    def test_the_audit_classifies_and_carries_the_band_and_source(self, conn, gym):
        program, _, bike = gym
        log_standalone_bout(conn, bike, TODAY, 150 * 60, 2, source=Source.WEB, today=TODAY)
        audit = audit_logged_cardio(conn, program, window="7d", today=TODAY)
        assert audit == {
            "weekly_minutes": Fraction(150), "status": "in_band",
            "band": {"mv": 150, "mev": 150, "mav": 300}, "source": CARDIO_BAND_SOURCE,
        }
        assert CARDIO_BAND_SOURCE == "WHO 2020: 150–300 min moderate a week; vigorous counts double"


class TestAudit:
    def test_planned_minutes_are_min_lo_times_card_frequency_and_zone_4_doubles(self, conn, gym):
        program, (a, b), bike = gym
        create_cardio_slot(conn, a, bike, 20, 30, 2)
        create_cardio_slot(conn, b, _exercise(conn, "rower"), 10, 15, 4)
        assert planned_cardio_minutes(conn, program, today=TODAY) == (
            20 * Fraction(3, 2) + 2 * 10 * Fraction(3, 2)
        )

    def test_a_program_with_no_cardio_plans_zero_and_reads_below(self, conn, gym):
        program, _, _ = gym
        assert audit_cardio(conn, program, today=TODAY)["weekly_minutes"] == 0
        assert audit_cardio(conn, program, today=TODAY)["status"] == "below_mv"


class TestTheBand:
    @pytest.mark.parametrize("minutes,status", [
        (149, "below_mv"), (150, "in_band"), (300, "in_band"), (301, "above_mav"),
    ])
    def test_the_classes(self, conn, gym, minutes, status):
        program, _, bike = gym
        log_standalone_bout(conn, bike, TODAY, minutes * 60, 2, source=Source.WEB, today=TODAY)
        assert audit_logged_cardio(conn, program, window="7d", today=TODAY)["status"] == status

    def test_an_override_moves_the_class_and_reset_restores_it(self, conn, gym):
        program, _, bike = gym
        log_standalone_bout(conn, bike, TODAY, 100 * 60, 2, source=Source.WEB, today=TODAY)
        set_cardio_band(mv=60, mev=90)
        assert audit_logged_cardio(conn, program, window="7d", today=TODAY)["status"] == "in_band"
        set_cardio_band(mev=120)
        assert audit_logged_cardio(conn, program, window="7d", today=TODAY)["status"] == "maintaining"
        reset_cardio_band()
        assert get_cardio_band() == {"mv": 150, "mev": 150, "mav": 300}

    @pytest.mark.parametrize("kwargs", [
        {}, {"mv": -1}, {"mav": 1.5}, {"mev": True}, {"mv": 200}, {"mav": 100},
    ])
    def test_set_cardio_band_refuses(self, kwargs):
        with pytest.raises(ValueError):
            set_cardio_band(**kwargs)
        assert get_cardio_band() == {"mv": 150, "mev": 150, "mav": 300}
