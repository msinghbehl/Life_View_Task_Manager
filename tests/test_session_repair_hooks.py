"""Ticket 109 (LVTM-0034): the parts of the ticket's own numbered test
list that are about the economy's STATE moving correctly across time and
write paths, rather than about one fold's pure output --

- test 5: backfilling a missing Session restores XP in full, and the
  Mark and Streak move with it.
- test 6: the Streak is untouched by a graded-down Session.
- test 9: (LVTM-0040, rewritten) the Level is the fold: a stored peak
  props nothing up, and a void lowers it.
- test 10: `finish_session`/`void_set`/`correct_prescription` each
  queue a coaching-note regeneration.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.coaching_note import store_coaching_note
from core.coaching_regen_queue import _month_start, period_key_for
from core.economy.habit_units import fold_habit_economy
from core.economy.level import _all_time_positive_xp, level, level_curve_floor
from core.economy.price import round_xp
from core.habit_log import current_streak, log_completion
from core.habits import ScheduleKind, create_habit
from core.economy.heatmap import MarkState, mark_for_day
from core.training.programs import create_card, create_program
from core.training.session_correction import correct_prescription
from core.training.session_log import log_set, void_set
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from core.sources import Source

_ESTABLISHED = date(2020, 1, 1)
_FAR_FUTURE = date(2030, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


_exercise_counter = 0


def _make_exercise(conn: sqlite3.Connection) -> int:
    global _exercise_counter
    _exercise_counter += 1
    slug = f"exercise_{_exercise_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.title()),
    )
    conn.commit()
    return cursor.lastrowid


def _n_per_week_habit(conn: sqlite3.Connection, start: date, n: int = 3) -> int:
    return create_habit(conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=n)


def _linked_program(conn: sqlite3.Connection, habit_id: int, target_sets: int) -> int:
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "PPL", habit_id=habit_id, today=_ESTABLISHED)
    card_id = create_card(conn, program_id, "Push")
    create_slot(conn, card_id, exercise_id, target_sets, 8, 12, 135)
    return program_id


def _open_log_finish(
    conn: sqlite3.Connection, program_id: int, day: date, logged: int
) -> tuple[int, int]:
    session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
    ps_id = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["id"]
    for _ in range(logged):
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
    finish_session(conn, session_id, today=_FAR_FUTURE)
    return session_id, ps_id


def _pending_regen(conn: sqlite3.Connection, repaired_on: date) -> bool:
    key = period_key_for(_month_start(repaired_on))
    row = conn.execute(
        "SELECT id FROM coaching_note_regen_queue WHERE period_key = ? AND processed_at IS NULL",
        (key,),
    ).fetchone()
    return row is not None


def _seed_note(conn: sqlite3.Connection, for_day: date) -> None:
    store_coaching_note(conn, period_key_for(_month_start(for_day)), "placeholder note")


class TestBackfillRestoresXpMarkAndStreak:
    """Ticket 109's test 5. ⚠️ Mutant: gate the restore on a date window
    -- `habit_day_completeness` takes no `today`/window parameter at all,
    structurally unable to special-case "how long ago was this
    backfilled"; see the worker report for the manual mutation proof."""

    def test_backfilling_two_missing_sessions_restores_the_week_in_full(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Monday, anchors the week [Mon..Sun]
        week_end = start + timedelta(days=6)
        as_of = week_end + timedelta(days=1)
        mon, wed, fri = start, start + timedelta(days=2), start + timedelta(days=4)

        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)

        # Only Monday is logged at all -- habit AND Session, fully.
        log_completion(conn, habit_id, mon, mon, source=Source.SCRIPT)
        _open_log_finish(conn, program_id, mon, logged=5)

        before_fold = fold_habit_economy(conn, habit_id, as_of)
        before_earned = sum(e.xp for e in before_fold.earned)
        before_forgone = sum(f.xp for f in before_fold.forgone)
        before_mark = mark_for_day(conn, week_end)
        before_streak = current_streak(conn, habit_id, as_of)

        assert before_earned == 10  # Monday's one full unit
        assert before_forgone == 20  # Wed + Fri shortfall, full price each
        assert before_mark == MarkState.NONE_MET  # week FAILED (1 of 3)
        assert before_streak == 0  # broken

        # Weeks later: backfill BOTH the Habit completions (ordinary
        # backfill, pre-existing behaviour) AND the Sessions (ticket 109)
        # for Wed and Fri -- the one true way to "log it properly late".
        log_completion(conn, habit_id, wed, _FAR_FUTURE, source=Source.SCRIPT)
        log_completion(conn, habit_id, fri, _FAR_FUTURE, source=Source.SCRIPT)
        _open_log_finish(conn, program_id, wed, logged=5)
        _open_log_finish(conn, program_id, fri, logged=5)

        after_fold = fold_habit_economy(conn, habit_id, as_of)
        after_earned = sum(e.xp for e in after_fold.earned)
        after_forgone = sum(f.xp for f in after_fold.forgone)
        after_mark = mark_for_day(conn, week_end)
        after_streak = current_streak(conn, habit_id, as_of)

        assert after_earned == 30  # all 3 units, full price -- restored in full
        assert after_forgone == 0
        assert after_mark == MarkState.ALL_SATISFIED  # moved
        assert after_streak == 1  # moved: the week is MET now


class TestStreakUntouchedByGradedSessions:
    """Ticket 109's test 6: 3 attended weeks, every Session half-finished
    -- the Streak still reads 3."""

    def test_three_weeks_of_half_sessions_still_streak_three(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)  # Monday
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=10)

        for week in range(3):
            week_start = start + timedelta(weeks=week)
            for offset in (0, 2, 4):  # Mon/Wed/Fri -- 3 of 3, every week
                d = week_start + timedelta(days=offset)
                log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
                _open_log_finish(conn, program_id, d, logged=5)  # half of 10

        as_of = start + timedelta(weeks=3)  # the 3rd week has closed
        assert current_streak(conn, habit_id, as_of) == 3

        # The grading is real -- it is NOT that nothing happened.
        fold = fold_habit_economy(conn, habit_id, as_of)
        assert sum(f.xp for f in fold.forgone) > 0  # half-sessions did Forgo something
        assert sum(e.xp for e in fold.earned) > 0  # but still earned the graded half


def _fold(conn: sqlite3.Connection) -> int:
    return round_xp(_all_time_positive_xp(conn, _FAR_FUTURE))


class TestTheLevelIsTheFold:
    """Ticket 109's test 9, rewritten for LVTM-0040: there is no stored
    peak, so `finish_session` cannot hold a stale-high one and `void_set`
    lowers the fold."""

    def test_finish_session_does_not_hold_a_stale_high_peak(self, conn: sqlite3.Connection):
        conn.execute("UPDATE economy_state SET xp_high_water = ? WHERE id = 1", (10_000,))
        conn.commit()

        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=10)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        _open_log_finish(conn, program_id, start, logged=1)  # trivial, low-XP

        assert level(conn, _FAR_FUTURE) < level_curve_floor(10_000)  # the dead column props nothing up

    def test_void_set_lowers_the_fold(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        session_id, ps_id = _open_log_finish(conn, program_id, start, logged=5)  # full

        peak_before = _fold(conn)
        assert peak_before > 0

        logged_set_id = conn.execute(
            "SELECT id FROM logged_set WHERE prescribed_set_id = ? AND voided_at IS NULL",
            (ps_id,),
        ).fetchone()["id"]
        void_set(conn, session_id, logged_set_id, today=_FAR_FUTURE)

        assert _fold(conn) < peak_before


# ⚠️ `void_session`'s own repair-hook wiring (H2a) and the inactive-day
# laundering path it closes (H2b) live in
# `tests/test_session_void_repair_hooks.py`, split out to stay under this
# file's ~300-line convention.


class TestEveryWritePathReFolds:
    """Ticket 109's test 10: finish, void-a-set and Correct each
    queue a coaching-note regeneration -- not just
    the happy (finish) path."""

    def test_finish_session_queues_a_regeneration(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        _seed_note(conn, start)

        session_id = open_session(conn, program_id, start, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        assert not _pending_regen(conn, start)
        finish_session(conn, session_id, today=_FAR_FUTURE)
        assert _pending_regen(conn, start)

    def test_void_set_queues_a_regeneration(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        # No note exists yet while finishing, so `finish_session`'s own
        # hook no-ops here -- isolating THIS test to `void_set`'s call.
        session_id, ps_id = _open_log_finish(conn, program_id, start, logged=5)
        _seed_note(conn, start)
        assert not _pending_regen(conn, start)

        logged_set_id = conn.execute(
            "SELECT id FROM logged_set WHERE prescribed_set_id = ? AND voided_at IS NULL",
            (ps_id,),
        ).fetchone()["id"]
        void_set(conn, session_id, logged_set_id, today=_FAR_FUTURE)
        assert _pending_regen(conn, start)

    def test_correct_prescription_queues_a_regeneration(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        habit_id = _n_per_week_habit(conn, start, n=3)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        session_id, ps_id = _open_log_finish(conn, program_id, start, logged=5)
        _seed_note(conn, start)
        assert not _pending_regen(conn, start)

        correct_prescription(
            conn, session_id, ps_id, target_sets=10, rep_lo=8, rep_hi=12, load=135, today=_FAR_FUTURE
        )
        assert _pending_regen(conn, start)
