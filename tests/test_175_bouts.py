"""Ticket 175 D7/D8: the Bout writers, and no Bout touching a Habit."""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.bouts import (
    backfill_bout,
    correct_bout,
    log_bout,
    log_standalone_bout,
    void_bout,
)
from core.training.cardio_slots import create_cardio_slot
from core.training.programs import create_card, create_program
from core.training.sessions import finish_session, open_session, void_session
from core.training.slots import create_slot

DAY = date(2026, 3, 2)
WEB = Source.WEB


def _exercise(conn: sqlite3.Connection, slug: str, kind: str = "cardio") -> int:
    eid = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json, kind) "
        "VALUES (?, ?, 'beginner', '[]', '[]', ?)",
        (slug, slug.title(), kind),
    ).lastrowid
    conn.commit()
    return eid


@pytest.fixture
def opened(conn: sqlite3.Connection) -> tuple[int, int, int]:
    """`(session_id, prescribed_bout_id, habit_id)` on a gym-Habit Program."""
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    habit = create_habit(conn, area, "Gym", ScheduleKind.N_PER_WEEK, date(2020, 1, 1),
                         n_per_week=3)
    program = create_program(conn, area, "P", today=date(2020, 1, 1), habit_id=habit)
    card = create_card(conn, program, "A")
    create_slot(conn, card, _exercise(conn, "bench", "strength"), 3, 8, 12, 1350)
    create_cardio_slot(conn, card, _exercise(conn, "run"), 25, 35, 2)
    session = open_session(conn, program, DAY, source=Source.SCRIPT)
    pb = conn.execute(
        "SELECT id FROM prescribed_bout WHERE session_id = ?", (session,)
    ).fetchone()["id"]
    return session, pb, habit


def _bout(conn, bout_id):
    return conn.execute("SELECT * FROM bout WHERE id = ?", (bout_id,)).fetchone()


def _completions(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM habit_completion").fetchone()[0]


class TestLogBout:
    def test_logs_against_an_open_session(self, conn, opened):
        session, pb, _ = opened
        bout = log_bout(conn, session, pb, 1920, 2, distance_m=5400, avg_hr=141, source=WEB)
        row = _bout(conn, bout)
        assert (row["session_id"], row["prescribed_bout_id"], row["performed_on"]) == (
            session, pb, "2026-03-02")
        assert (row["duration_s"], row["distance_m"], row["zone"], row["avg_hr"]) == (
            1920, 5400, 2, 141)
        assert row["source"] == "web"
        assert row["exercise_id"] == conn.execute(
            "SELECT exercise_id FROM prescribed_bout WHERE id = ?", (pb,)
        ).fetchone()[0]

    def test_refuses_a_finished_or_voided_session(self, conn, opened):
        session, pb, _ = opened
        finish_session(conn, session, today=DAY)
        with pytest.raises(ValueError, match="finished"):
            log_bout(conn, session, pb, 60, 2, source=WEB)
        void_session(conn, session, today=DAY)
        with pytest.raises(ValueError, match="voided"):
            log_bout(conn, session, pb, 60, 2, source=WEB)

    def test_refuses_a_prescription_of_another_session(self, conn, opened):
        session, pb, _ = opened
        with pytest.raises(ValueError, match="does not belong"):
            log_bout(conn, session, pb + 99, 60, 2, source=WEB)

    @pytest.mark.parametrize(
        "duration, zone, distance, hr",
        [(0, 2, None, None), (-60, 2, None, None), (60.5, 2, None, None),
         (True, 2, None, None), (60, 0, None, None), (60, 6, None, None),
         (60, 2, 0, None), (60, 2, -5, None), (60, 2, 1.5, None),
         (60, 2, None, 29), (60, 2, None, 251)],
    )
    def test_refuses_bad_amounts(self, conn, opened, duration, zone, distance, hr):
        session, pb, _ = opened
        with pytest.raises(ValueError):
            log_bout(conn, session, pb, duration, zone, distance_m=distance, avg_hr=hr,
                     source=WEB)
        assert conn.execute("SELECT COUNT(*) FROM bout").fetchone()[0] == 0


class TestStandalone:
    def test_logs_a_standalone_bout(self, conn):
        run = _exercise(conn, "run")
        bout = log_standalone_bout(conn, run, date(2026, 3, 1), 1800, 2, distance_m=5000,
                                   source=WEB, today=DAY)
        row = _bout(conn, bout)
        assert (row["session_id"], row["prescribed_bout_id"]) == (None, None)
        assert (row["performed_on"], row["duration_s"]) == ("2026-03-01", 1800)

    def test_refuses_a_strength_exercise(self, conn):
        squat = _exercise(conn, "squat", "strength")
        with pytest.raises(ValueError, match="is strength"):
            log_standalone_bout(conn, squat, DAY, 1800, 2, source=WEB, today=DAY)

    def test_refuses_a_future_date(self, conn):
        run = _exercise(conn, "run")
        with pytest.raises(ValueError, match="future"):
            log_standalone_bout(conn, run, date(2026, 3, 3), 1800, 2, source=WEB, today=DAY)

    @pytest.mark.parametrize("duration", [0, -1])
    def test_refuses_a_zero_or_negative_duration(self, conn, duration):
        run = _exercise(conn, "run")
        with pytest.raises(ValueError, match="duration"):
            log_standalone_bout(conn, run, DAY, duration, 2, source=WEB, today=DAY)


class TestVoidCorrectBackfill:
    def test_void_sets_voided_at_and_refuses_twice(self, conn):
        bout = log_standalone_bout(conn, _exercise(conn, "run"), DAY, 60, 2, source=WEB,
                                   today=DAY)
        void_bout(conn, bout, today=DAY)
        assert _bout(conn, bout)["voided_at"] is not None
        assert conn.execute("SELECT COUNT(*) FROM bout_live").fetchone()[0] == 0
        with pytest.raises(ValueError, match="already voided"):
            void_bout(conn, bout, today=DAY)

    def test_void_refuses_a_bout_of_a_voided_session(self, conn, opened):
        session, pb, _ = opened
        bout = log_bout(conn, session, pb, 60, 2, source=WEB)
        void_session(conn, session, today=DAY)
        with pytest.raises(ValueError, match="voided"):
            void_bout(conn, bout, today=DAY)

    @pytest.mark.parametrize("finish", [False, True])
    def test_correct_edits_in_place_on_an_open_or_finished_session(self, conn, opened, finish):
        session, pb, _ = opened
        bout = log_bout(conn, session, pb, 1800, 2, source=WEB)
        if finish:
            finish_session(conn, session, today=DAY)
        correct_bout(conn, bout, duration_s=1920, distance_m=5400, zone=3, avg_hr=150,
                     today=DAY)
        row = _bout(conn, bout)
        assert (row["duration_s"], row["distance_m"], row["zone"], row["avg_hr"]) == (
            1920, 5400, 3, 150)
        assert row["voided_at"] is None
        assert conn.execute("SELECT COUNT(*) FROM bout").fetchone()[0] == 1

    def test_correct_can_clear_an_optional_field(self, conn):
        bout = log_standalone_bout(conn, _exercise(conn, "run"), DAY, 60, 2, distance_m=100,
                                   source=WEB, today=DAY)
        correct_bout(conn, bout, distance_m=None, today=DAY)
        assert _bout(conn, bout)["distance_m"] is None

    def test_correct_refuses_a_no_op_a_bad_value_and_a_voided_bout(self, conn, opened):
        session, pb, _ = opened
        bout = log_bout(conn, session, pb, 1800, 2, source=WEB)
        with pytest.raises(ValueError, match="change nothing"):
            correct_bout(conn, bout, duration_s=1800, zone=2, today=DAY)
        with pytest.raises(ValueError, match="change nothing"):
            correct_bout(conn, bout, today=DAY)
        with pytest.raises(ValueError):
            correct_bout(conn, bout, duration_s=0, today=DAY)
        void_bout(conn, bout, today=DAY)
        with pytest.raises(ValueError, match="voided"):
            correct_bout(conn, bout, duration_s=60, today=DAY)
        void_session(conn, session, today=DAY)

    def test_backfill_needs_a_finished_session(self, conn, opened):
        session, pb, _ = opened
        with pytest.raises(ValueError, match="not finished"):
            backfill_bout(conn, session, pb, 600, 2, source=WEB, today=DAY)
        finish_session(conn, session, today=DAY)
        bout = backfill_bout(conn, session, pb, 600, 2, avg_hr=120, source=WEB, today=DAY)
        assert (_bout(conn, bout)["session_id"], _bout(conn, bout)["avg_hr"]) == (session, 120)
        with pytest.raises(ValueError):
            backfill_bout(conn, session, pb, 0, 2, source=WEB, today=DAY)
        void_session(conn, session, today=DAY)
        with pytest.raises(ValueError, match="voided"):
            backfill_bout(conn, session, pb, 600, 2, source=WEB, today=DAY)


def test_no_bout_completes_or_uncompletes_a_habit(conn, opened):
    session, pb, _ = opened
    before = _completions(conn)
    bout = log_bout(conn, session, pb, 1800, 2, source=WEB)
    standalone = log_standalone_bout(conn, _exercise(conn, "walk"), DAY, 600, 1, source=WEB,
                                     today=DAY)
    correct_bout(conn, bout, duration_s=1900, today=DAY)
    void_bout(conn, standalone, today=DAY)
    assert _completions(conn) == before
