"""Ticket 107b's test 10, as amended by ticket 109 (LVTM-0034).

**Before 109**: nothing in the economy or the heatmap folded over the
training tables at all, regardless of `program.habit_id`. **After 109**:
that is only still true when `program.habit_id` is NOT linked to the
Habit being folded -- `TestUnlinkedTrainingDataStillDoesNotFold` below
guards exactly that case, unchanged. A Program genuinely linked via
`habit_id` is now deliberately wired into the fold (that is 109's whole
point), so `TestLinkedTrainingDataIsGraded` asserts the NEW, graded
numbers instead of the old "byte-identical" claim -- see
`tests/test_session_completeness_economy.py` (⚠️ not
`tests/test_economy_habit_units.py`, a dead pointer fixed here) and
`tests/test_heatmap.py`'s `TestGradedHabitMark` for the dedicated 109
coverage this file does not duplicate.

⚠️ Read `updates/shipped/58-event-rows-record-their-surface.md` first
(per the original phase brief): its equivalent test passed against a real
mutant because it compared a `Level` that was 0 on both sides (a stored
high-water mark, LVTM-0027, that a fold starting to read a new column
cannot move) and used a heatmap range that missed the week-closing day.
This suite instead uses:

- an **n_per_week Habit fold** (`core.economy.habit_units
  .fold_habit_economy`) with real completions logged, so the XP figure
  compared is non-zero and can actually move if training data were ever
  wired into it by mistake;
- `core.economy.heatmap.mark_for_day` evaluated on the WEEK-CLOSING day itself
  (the last day of the anchored week), not some day safely inside it; and
- `core.habit_log.current_streak`, a genuine fold, not the stored
  `best_streak` high-water column.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.economy.habit_units import fold_habit_economy
from core.habit_log import current_streak, log_completion
from core.habits import ScheduleKind, create_habit
from core.economy.heatmap import MarkState, mark_for_day
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, set_rir
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from core.sources import Source

# Establishment date for test Programs: deliberately earlier than every
# date any test in this file uses, so `resolve_active_as_of` always finds a
# version in force. Tests that care about establishment pass their own.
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


def _figures(conn: sqlite3.Connection, habit_id: int, week_end: date, as_of: date) -> dict:
    fold = fold_habit_economy(conn, habit_id, as_of)
    return {
        "earned_xp": sum(e.xp for e in fold.earned),
        "forgone_xp": sum(f.xp for f in fold.forgone),
        "mark": mark_for_day(conn, week_end),
        "streak": current_streak(conn, habit_id, as_of),
    }


class TestLinkedTrainingDataIsGraded:
    """⚠️ This class used to be `TestNothingFoldsOverTrainingYet` and
    asserted `after == before` here -- true only through ticket 107b.
    Ticket 109 (LVTM-0034) deliberately wires a HABIT-LINKED Program's
    Sessions into the fold, so a Program whose `habit_id` names the Habit
    being folded is no longer an "unrelated fixture"; it is the feature.
    This test is kept here (rather than deleted) specifically BECAUSE it
    was the regression guard for accidental linkage -- it now guards the
    opposite direction: that linked training data moves the fold by
    EXACTLY the graded amount, not by more, less, or not at all."""

    def test_two_of_three_sessions_unlogged_grades_the_week(self, conn: sqlite3.Connection):
        area_id = _area_id(conn)
        start = date(2026, 8, 3)  # Monday, anchors the week [Mon..Sun]
        week_end = start + timedelta(days=6)  # Sunday -- the week-closing day
        as_of = week_end + timedelta(days=1)  # the week must be CLOSED to fold

        habit_id = create_habit(
            conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=3
        )
        # 3 of 3 required completions this week -- a MET week (the Streak
        # does not grade, LVTM-0034) -- logged Mon/Wed/Fri.
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)  # Mon
        log_completion(
            conn, habit_id, start + timedelta(days=2), start + timedelta(days=2), source=Source.SCRIPT
        )  # Wed
        log_completion(
            conn, habit_id, start + timedelta(days=4), start + timedelta(days=4), source=Source.SCRIPT
        )  # Fri

        before = _figures(conn, habit_id, week_end, as_of)
        assert before["earned_xp"] == 30  # 3 units x (rate 5 x weight 2), ungraded
        assert before["mark"] == MarkState.ALL_SATISFIED
        assert before["streak"] == 1

        # A Program LINKED to this Habit, established well before `start`
        # so `resolve_active_as_of` always finds a version -- a Session is
        # opened and FULLY logged only for Monday; Wed and Fri are ticked
        # (`log_completion` above) but never trained in `/train` at all.
        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, area_id, "PPL", habit_id=habit_id, today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        create_slot(conn, card_id, exercise_id, 3, 8, 12, 135)
        session_id = open_session(conn, program_id, start, source=Source.SCRIPT)
        detail_ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        log_set(conn, session_id, detail_ps_id, 10, 135, source=Source.SCRIPT)
        log_set(conn, session_id, detail_ps_id, 9, 135, source=Source.SCRIPT)
        log_set(conn, session_id, detail_ps_id, 8, 135, source=Source.SCRIPT)
        set_rir(conn, session_id, detail_ps_id, 1)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        after = _figures(conn, habit_id, week_end, as_of)
        # Monday: Completeness 1 (full Session) -> pays its ordinary 10.
        # Wed/Fri: Completeness 0 (ticked, never opened in `/train`, and
        # the Program was active) -> pay 0 each and Forgo the full 10
        # each -- LVTM-0034's "an unopened Session on a ticked gym day
        # pays zero" (ticket 109's test 4), applied twice in one week.
        assert after["earned_xp"] == 10
        assert after["forgone_xp"] == 20
        # ⚠️ The Streak does NOT grade -- you went 3 times, so it still
        # counts, exactly as before any Program existed.
        assert after["streak"] == before["streak"] == 1
        # The Mark grades with the XP (LVTM-0022): 1 of 3 units fully
        # satisfied degrades the week-closing day from ALL_SATISFIED.
        assert after["mark"] == MarkState.PARTIAL


class TestUnlinkedTrainingDataStillDoesNotFold:
    """The surviving half of 107b's original guarantee: a Program with NO
    `habit_id` link (or linked to a DIFFERENT Habit than the one being
    folded) still contributes nothing, exactly as before ticket 109 --
    `core.training.completeness._program_for_habit` finds no row, so
    `habit_day_completeness` returns `Fraction(1)` unconditionally."""

    def test_a_failed_week_with_unlinked_training_data_still_matches_without_it(
        self, conn: sqlite3.Connection
    ):
        """Mirror of the ticket's own instruction to compare a fixture
        WITH training data against an equivalent one WITHOUT it -- this
        time on a FAILED (forgone-XP-bearing) week, so a fold that
        accidentally started reading `logged_set` to "help" Completeness
        would have an actual forgone figure to corrupt."""
        area_id = _area_id(conn)
        start = date(2026, 8, 3)  # Monday
        week_end = start + timedelta(days=6)
        as_of = week_end + timedelta(days=1)

        habit_id = create_habit(
            conn, area_id, "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=3
        )
        # Only 1 of 3 required completions -- a FAILED week.
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)

        before = _figures(conn, habit_id, week_end, as_of)
        assert before["forgone_xp"] > 0
        assert before["mark"] in (MarkState.NONE_MET, MarkState.PARTIAL)

        exercise_id = _make_exercise(conn)
        program_id = create_program(conn, area_id, "PPL", today=_ESTABLISHED)
        card_id = create_card(conn, program_id, "Push")
        create_slot(conn, card_id, exercise_id, 5, 5, 5, 500)
        session_id = open_session(conn, program_id, start + timedelta(days=1), source=Source.SCRIPT)
        detail_ps_id = conn.execute(
            "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
        ).fetchone()["id"]
        for _ in range(5):
            log_set(conn, session_id, detail_ps_id, 5, 500, source=Source.SCRIPT)
        finish_session(conn, session_id, today=date(2030, 1, 1))

        after = _figures(conn, habit_id, week_end, as_of)
        assert after == before
