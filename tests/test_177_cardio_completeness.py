"""Ticket 177 D3/D4: a cardio Slot is one Completeness unit, LVTM-0034's twin.

`units = prescribed_sets + prescribed_bouts`, and each prescribed Bout earns
`min(1, minutes logged against it / min_lo)`. A standalone Bout is never read.
A Card may now hold only cardio."""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

import pytest

from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.bouts import log_bout, log_standalone_bout, void_bout
from core.training.cardio_slots import create_cardio_slot, delete_cardio_slot
from core.training.completeness import habit_day_completeness
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import open_session
from core.training.slots import create_slot, delete_slot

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
def linked(conn: sqlite3.Connection):
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    habit = create_habit(conn, area, "Gym", ScheduleKind.N_PER_WEEK, date(2020, 1, 1), n_per_week=3)
    program = create_program(conn, area, "P", today=date(2020, 1, 1), habit_id=habit)
    card = create_card(conn, program, "A")
    return habit, program, card, _exercise(conn, "bike")


def _open(conn, program):
    session = open_session(conn, program, DAY, source=Source.SCRIPT)
    pb = conn.execute(
        "SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)
    ).fetchone()
    return session, (pb["id"] if pb else None)


def _grade(conn, habit):
    return habit_day_completeness(conn, habit, DAY)


class TestTheCardioUnit:
    def test_half_the_range_bottom_is_half_the_unit(self, conn, linked):
        habit, program, card, bike = linked
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        log_bout(conn, session, pb, 10 * 60, 2, source=Source.WEB)
        assert _grade(conn, habit) == Fraction(1, 2)

    def test_minutes_from_several_bouts_add_exactly(self, conn, linked):
        habit, program, card, bike = linked
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        log_bout(conn, session, pb, 6 * 60, 2, source=Source.WEB)
        log_bout(conn, session, pb, 4 * 60 + 5, 3, source=Source.WEB)
        grade = _grade(conn, habit)
        assert type(grade) is Fraction and grade == Fraction(605, 1200)

    def test_bouts_past_the_range_bottom_cap_at_one_unit(self, conn, linked):
        habit, program, card, bike = linked
        create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        log_bout(conn, session, pb, 60 * 60, 2, source=Source.WEB)
        assert _grade(conn, habit) == Fraction(1, 4)

    def test_strength_and_cardio_units_mix(self, conn, linked):
        habit, program, card, bike = linked
        create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        ps = session_detail(conn, session)["exercises"][0]["prescribed_set"]["id"]
        for _ in range(2):
            log_set(conn, session, ps, 10, 1350, source=Source.WEB)
        log_bout(conn, session, pb, 10 * 60, 2, source=Source.WEB)
        assert _grade(conn, habit) == Fraction(5, 8)

    def test_extra_sets_never_buy_a_missed_cardio_unit(self, conn, linked):
        habit, program, card, bike = linked
        create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, _ = _open(conn, program)
        ps = session_detail(conn, session)["exercises"][0]["prescribed_set"]["id"]
        for _ in range(4):
            log_set(conn, session, ps, 10, 1350, source=Source.WEB)
        assert _grade(conn, habit) == Fraction(3, 4)

    def test_an_unlogged_cardio_slot_is_a_missing_unit(self, conn, linked):
        habit, program, card, bike = linked
        create_slot(conn, card, _exercise(conn, "bench", "strength"), 1, 8, 12, 1350)
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, _ = _open(conn, program)
        ps = session_detail(conn, session)["exercises"][0]["prescribed_set"]["id"]
        log_set(conn, session, ps, 10, 1350, source=Source.WEB)
        assert _grade(conn, habit) == Fraction(1, 2)

    def test_a_voided_bout_is_not_counted(self, conn, linked):
        habit, program, card, bike = linked
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        bout = log_bout(conn, session, pb, 20 * 60, 2, source=Source.WEB)
        void_bout(conn, bout, today=DAY)
        assert _grade(conn, habit) == Fraction(0)

    def test_a_standalone_bout_on_the_gym_day_changes_nothing(self, conn, linked):
        habit, program, card, bike = linked
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        log_bout(conn, session, pb, 5 * 60, 2, source=Source.WEB)
        before = _grade(conn, habit)
        log_standalone_bout(conn, bike, DAY, 40 * 60, 2, source=Source.WEB, today=DAY)
        assert before == Fraction(1, 4)
        assert _grade(conn, habit) == before


class TestCardioOnlyCards:
    def test_a_cardio_only_card_opens_and_grades(self, conn, linked):
        habit, program, card, bike = linked
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        session, pb = _open(conn, program)
        assert session_detail(conn, session)["prescribed_sets"] == 0
        assert _grade(conn, habit) == Fraction(0)
        log_bout(conn, session, pb, 20 * 60, 2, source=Source.WEB)
        assert _grade(conn, habit) == Fraction(1)

    def test_a_card_with_neither_kind_is_refused(self, conn, linked):
        _, program, _, _ = linked
        with pytest.raises(ValueError, match="no live slots"):
            open_session(conn, program, DAY, source=Source.SCRIPT)
        assert conn.execute("SELECT COUNT(*) FROM session").fetchone()[0] == 0

    def test_the_last_strength_slot_may_go_when_the_card_has_cardio(self, conn, linked):
        habit, program, card, bike = linked
        bench = create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
        create_cardio_slot(conn, card, bike, 20, 30, 2)
        delete_slot(conn, bench)
        assert open_session(conn, program, DAY, source=Source.SCRIPT) > 0

    def test_the_last_cardio_slot_of_a_cardio_only_card_stays(self, conn, linked):
        _, _, card, bike = linked
        slot = create_cardio_slot(conn, card, bike, 20, 30, 2)
        with pytest.raises(ValueError, match="last one"):
            delete_cardio_slot(conn, slot)

    def test_the_last_strength_slot_of_a_strength_only_card_stays(self, conn, linked):
        _, _, card, _ = linked
        bench = create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
        with pytest.raises(ValueError, match="last one"):
            delete_slot(conn, bench)
