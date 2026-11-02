"""`core.training.completeness.habit_day_completeness`/
`habit_period_completeness` -- ticket 109, LVTM-0034's atomic Completeness
primitive, tested directly rather than only through the full economy
fold (`tests/test_economy_habit_units.py`) or the heatmap
(`tests/test_heatmap.py`)."""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.habits import ScheduleKind, create_habit
from core.training.programs import create_card, create_program
from core.training.session_log import log_set
from core.training.sessions import open_session, void_session
from core.training.slots import create_slot
from core.sources import Source
from core.training.completeness import habit_day_completeness, habit_period_completeness

_ESTABLISHED = date(2020, 1, 1)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, slug: str = "bench_press") -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


def _habit_id(conn: sqlite3.Connection) -> int:
    """A bare Habit row -- `habit_day_completeness` only ever needs
    `habit_id` to look up `program.habit_id`, so no schedule Version is
    required for these unit-level tests."""
    cursor = conn.execute(
        "INSERT INTO habit (area_id, name, anchor_date, best_streak) VALUES (?, 'Gym', NULL, 0)",
        (_area_id(conn),),
    )
    conn.commit()
    return cursor.lastrowid


def _linked_program(
    conn: sqlite3.Connection, habit_id: int, target_sets: int = 3, *, established: date = _ESTABLISHED
) -> tuple[int, int]:
    """`(program_id, prescribed_set_template_card_id)` -- a Program
    linked to `habit_id` with one Card/Slot of `target_sets`."""
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "PPL", habit_id=habit_id, today=established)
    card_id = create_card(conn, program_id, "Push")
    create_slot(conn, card_id, exercise_id, target_sets, 8, 12, 135)
    return program_id, card_id


class TestNoLinkedProgram:
    def test_a_habit_with_no_program_is_always_fully_complete(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        assert habit_day_completeness(conn, habit_id, date(2026, 8, 3)) == Fraction(1)


class TestPreProgramHistory:
    def test_a_day_before_the_program_existed_is_fully_complete(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        _linked_program(conn, habit_id, established=date(2026, 6, 1))
        # A day genuinely before the Program's own establishment -- LVTM-0034's
        # "no prescription exists" branch, not a Session lookup.
        assert habit_day_completeness(conn, habit_id, date(2026, 1, 1)) == Fraction(1)


class TestSessionExists:
    def test_a_full_session_is_completeness_one(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        program_id, card_id = _linked_program(conn, habit_id, target_sets=3)
        day = date(2026, 8, 3)
        session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(3):
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        assert habit_day_completeness(conn, habit_id, day) == Fraction(1)

    def test_a_partial_session_is_logged_over_prescribed(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        program_id, card_id = _linked_program(conn, habit_id, target_sets=18)
        day = date(2026, 8, 3)
        session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(12):
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        assert habit_day_completeness(conn, habit_id, day) == Fraction(12, 18)

    def test_overlogging_caps_at_one_never_exceeds_it(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        program_id, card_id = _linked_program(conn, habit_id, target_sets=3)
        day = date(2026, 8, 3)
        session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(5):  # more sets than prescribed
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        assert habit_day_completeness(conn, habit_id, day) == Fraction(1)

    def test_an_abandoned_open_session_still_grades_its_logged_sets(
        self, conn: sqlite3.Connection
    ):
        """⚠️ Completeness never reads `finished_at` -- an opened-but-
        never-finished Session still has real `logged_set` rows to grade
        (LVTM-0034's own 'Session never opened', not 'never finished')."""
        habit_id = _habit_id(conn)
        program_id, card_id = _linked_program(conn, habit_id, target_sets=4)
        day = date(2026, 8, 3)
        session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        # Deliberately never finished.
        assert habit_day_completeness(conn, habit_id, day) == Fraction(1, 4)

    def test_a_voided_session_counts_as_never_opened(self, conn: sqlite3.Connection):
        # ⚠️ Uses a real scheduled Habit (`create_habit`), not the bare
        # `_habit_id()` fixture every other test in this class uses --
        # `void_session` now routes through `core.repair_hooks
        # .on_correction` (fix pass, H2a), which triggers a GLOBAL economy
        # re-fold that requires a schedule Version to exist. `_habit_id()`
        # deliberately has none (see `TestPeriodAverage`'s own comment on
        # why `finish_session` is avoided here for the same reason).
        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, _ESTABLISHED,
            weekdays=frozenset(range(7)),
        )
        program_id, card_id = _linked_program(conn, habit_id, target_sets=3)
        day = date(2026, 8, 3)
        session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(3):
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        void_session(conn, session_id, today=date(2030, 1, 1))
        # Voided -> treated exactly like "Session never opened"; the
        # Program is active and established before `day`, so this is 0,
        # not 1.
        assert habit_day_completeness(conn, habit_id, day) == Fraction(0)


class TestNoSessionAtAll:
    def test_program_active_and_no_session_is_zero(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        _linked_program(conn, habit_id)
        assert habit_day_completeness(conn, habit_id, date(2026, 8, 3)) == Fraction(0)

    def test_program_inactive_that_day_is_fully_complete(self, conn: sqlite3.Connection):
        from core.training.program_active import supersede_active

        habit_id = _habit_id(conn)
        program_id, _ = _linked_program(conn, habit_id, established=date(2026, 1, 1))
        supersede_active(conn, program_id, date(2026, 6, 1), False)  # deactivate
        # Takes effect the NEXT day boundary (2026-06-02); a day after
        # that reads "no prescription exists", exactly like pre-Program
        # history -- a deactivated Program should not zero out a day it
        # was never asking anything of.
        assert habit_day_completeness(conn, habit_id, date(2026, 6, 10)) == Fraction(1)

    def test_a_partial_session_on_an_inactive_day_still_reads_fully_complete(
        self, conn: sqlite3.Connection
    ):
        """Fix pass (H2): the laundering path this reordering closes.
        Before the fix, `habit_day_completeness` asked "is there a
        Session?" BEFORE "is the Program active?" -- so a Session with
        2 of 18 sets logged on an INACTIVE day graded `Fraction(2, 18)`
        instead of the `Fraction(1)` every other inactive day reads
        unconditionally. Resolving "active" first makes a Session's mere
        EXISTENCE irrelevant on an inactive day -- there is nothing being
        graded there, full stop."""
        from core.training.program_active import supersede_active

        habit_id = _habit_id(conn)
        program_id, _ = _linked_program(conn, habit_id, target_sets=18, established=date(2026, 1, 1))
        supersede_active(conn, program_id, date(2026, 6, 1), False)
        day = date(2026, 6, 10)  # inactive

        session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(2):  # 2 of 18 -- a bad session, if it were graded at all
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)

        assert habit_day_completeness(conn, habit_id, day) == Fraction(1)


class TestPeriodAverage:
    def test_averages_across_the_completions_that_satisfied_a_met_period(
        self, conn: sqlite3.Connection
    ):
        habit_id = _habit_id(conn)
        program_id, card_id = _linked_program(conn, habit_id, target_sets=4)
        full_day = date(2026, 8, 3)
        empty_day = date(2026, 8, 5)
        session_id = open_session(conn, program_id, full_day, source=Source.SCRIPT)
        ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(4):
            log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
        # Deliberately never finished -- Completeness does not read
        # `finished_at` (see `TestSessionExists`'s own abandoned-session
        # case), and finishing here would trigger `on_backfill`'s global
        # economy re-fold, which this file's bare `_habit_id` fixture
        # (no schedule Version, by design -- these are unit tests of the
        # Completeness primitive alone) is not built to survive.
        # No Session opened for `empty_day` -- Program active -> 0.
        avg = habit_period_completeness(conn, habit_id, [full_day, empty_day])
        assert avg == Fraction(1, 2)

    def test_empty_sequence_defaults_to_one(self, conn: sqlite3.Connection):
        habit_id = _habit_id(conn)
        assert habit_period_completeness(conn, habit_id, []) == Fraction(1)
