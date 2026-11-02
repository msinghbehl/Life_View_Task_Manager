"""Ticket 109 (LVTM-0034): `core.economy_habit_units.fold_habit_economy`
graded by Session Completeness. Covers the ticket's own numbered tests
1-4 and 8; tests 5-7 and 9-10 live in `tests/test_training_no_fold.py`
(5/6, the backfill/streak integration), `tests/test_heatmap.py` (7), and
`tests/test_session_repair_hooks.py` (9/10)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.economy_explain import explain_forgone
from core.economy_fold import forgone, growth
from core.economy_habit_units import fold_habit_economy
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.training.programs import create_card, create_program
from core.training.session_log import log_set
from core.training.sessions import open_session
from core.training.slots import create_slot
from core.sources import Source

_ESTABLISHED = date(2020, 1, 1)
_RATE_X_WEIGHT = 5 * 2  # habit_completion rate (5) x DEFAULT_WEIGHT (2) = 10


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


_exercise_counter = 0


def _make_exercise(conn: sqlite3.Connection, slug: str | None = None) -> int:
    global _exercise_counter
    if slug is None:
        _exercise_counter += 1
        slug = f"bench_press_{_exercise_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, level, cues_json, images_json) "
        "VALUES (?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title()),
    )
    conn.commit()
    return cursor.lastrowid


def _daily_gym_habit(conn: sqlite3.Connection, start: date) -> int:
    """A WEEKDAY_SET Habit scheduled every day -- one day is one period,
    so one Session maps to exactly one priced unit, the simplest fixture
    for testing Completeness in isolation from N-per-week's
    per-completion-date accounting (already covered by
    `tests/test_training_no_fold.py`)."""
    return create_habit(
        conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=frozenset(range(7))
    )


def _linked_program(
    conn: sqlite3.Connection, habit_id: int, target_sets: int, *, established: date = _ESTABLISHED
) -> int:
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "PPL", habit_id=habit_id, today=established)
    card_id = create_card(conn, program_id, "Push")
    create_slot(conn, card_id, exercise_id, target_sets, 8, 12, 135)
    return program_id


def _open_and_log(
    conn: sqlite3.Connection, program_id: int, day: date, logged_sets: int
) -> int:
    session_id = open_session(conn, program_id, day, source=Source.SCRIPT)
    ps_id = conn.execute(
        "SELECT id FROM prescribed_set WHERE session_id = ?", (session_id,)
    ).fetchone()["id"]
    for _ in range(logged_sets):
        log_set(conn, session_id, ps_id, 10, 135, source=Source.SCRIPT)
    return session_id


class TestPartialSessionSplitsEarnedAndForgone:
    """Ticket 109's test 1: 12 of 18 sets pays 12/18 and forgoes 6/18, as
    an exact `Fraction`, on both branches."""

    def test_12_of_18_pays_12_18_and_forgoes_6_18(self, conn: sqlite3.Connection):
        day = date(2026, 8, 3)
        habit_id = _daily_gym_habit(conn, day)
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)
        program_id = _linked_program(conn, habit_id, target_sets=18)
        _open_and_log(conn, program_id, day, logged_sets=12)

        fold = fold_habit_economy(conn, habit_id, day + timedelta(days=1))
        assert len(fold.earned) == 1
        assert len(fold.forgone) == 1
        full = Fraction(_RATE_X_WEIGHT)
        assert fold.earned[0].xp == full * Fraction(12, 18)
        assert fold.forgone[0].xp == full * Fraction(6, 18)
        assert isinstance(fold.earned[0].xp, Fraction)
        assert isinstance(fold.forgone[0].xp, Fraction)
        assert fold.earned[0].on == day
        assert fold.forgone[0].on == day
        # The two halves sum back to exactly one full unit -- "forgoes
        # the rest", nothing manufactured, nothing lost.
        assert fold.earned[0].xp + fold.forgone[0].xp == full


class TestFullSessionHasNoUplift:
    """Ticket 109's test 2: a full Session pays exactly
    `rate x Weight x Consistency` -- grading introduces no uplift."""

    def test_a_fully_logged_session_pays_the_ordinary_price(self, conn: sqlite3.Connection):
        day = date(2026, 8, 3)
        habit_id = _daily_gym_habit(conn, day)
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)
        program_id = _linked_program(conn, habit_id, target_sets=5)
        _open_and_log(conn, program_id, day, logged_sets=5)

        fold = fold_habit_economy(conn, habit_id, day + timedelta(days=1))
        assert len(fold.earned) == 1
        assert fold.earned[0].xp == Fraction(_RATE_X_WEIGHT)  # exactly 10, no more
        assert fold.forgone == ()  # nothing to Forgo at Completeness 1


class TestABiggerCardCannotPayMore:
    """Ticket 109's test 3, the LVTM-0014 regression test: same logged
    sets, prescription doubled -> XP falls, never rises."""

    def test_doubling_the_prescription_lowers_earned_xp(self, conn: sqlite3.Connection):
        day = date(2026, 8, 3)

        small_habit = _daily_gym_habit(conn, day)
        log_completion(conn, small_habit, day, day, source=Source.SCRIPT)
        small_program = _linked_program(conn, small_habit, target_sets=9)
        _open_and_log(conn, small_program, day, logged_sets=9)
        small_fold = fold_habit_economy(conn, small_habit, day + timedelta(days=1))

        big_habit = _daily_gym_habit(conn, day)
        log_completion(conn, big_habit, day, day, source=Source.SCRIPT)
        big_program = _linked_program(conn, big_habit, target_sets=18)
        _open_and_log(conn, big_program, day, logged_sets=9)  # same 9 sets logged
        big_fold = fold_habit_economy(conn, big_habit, day + timedelta(days=1))

        assert small_fold.earned[0].xp == Fraction(_RATE_X_WEIGHT)  # 9/9 = full
        assert big_fold.earned[0].xp == Fraction(_RATE_X_WEIGHT, 2)  # 9/18 = half
        assert big_fold.earned[0].xp < small_fold.earned[0].xp


class TestAnUnopenedSessionPaysZero:
    """Ticket 109's test 4: an unopened Session on a ticked gym day pays
    zero, and the Forgone row names 'Session not logged'."""

    def test_ticked_but_unlogged_pays_zero_and_forgoes_in_full(self, conn: sqlite3.Connection):
        day = date(2026, 8, 3)
        habit_id = _daily_gym_habit(conn, day)
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)
        _linked_program(conn, habit_id, target_sets=5)  # linked, but no Session opened

        fold = fold_habit_economy(conn, habit_id, day + timedelta(days=1))
        assert len(fold.earned) == 1
        assert fold.earned[0].xp == 0
        assert len(fold.forgone) == 1
        assert fold.forgone[0].xp == Fraction(_RATE_X_WEIGHT)  # the FULL unit, forgone

    def test_the_forgone_row_names_session_not_logged(self, conn: sqlite3.Connection):
        day = date(2026, 8, 3)
        habit_id = _daily_gym_habit(conn, day)
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)
        _linked_program(conn, habit_id, target_sets=5)

        reasons = explain_forgone(conn, day, day, day + timedelta(days=1))
        assert len(reasons) == 1
        assert "Session not logged" in reasons[0].headline

    def test_a_partially_graded_day_names_the_actual_set_counts(self, conn: sqlite3.Connection):
        day = date(2026, 8, 3)
        habit_id = _daily_gym_habit(conn, day)
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)
        program_id = _linked_program(conn, habit_id, target_sets=18)
        _open_and_log(conn, program_id, day, logged_sets=12)

        reasons = explain_forgone(conn, day, day, day + timedelta(days=1))
        assert len(reasons) == 1
        assert "12" in reasons[0].headline and "18" in reasons[0].headline
        assert "Session not logged" not in reasons[0].headline


class TestNothingPreProgramMoved:
    """Ticket 109's test 8: snapshot every XP figure over a window
    entirely before the Program existed, both before and after creating
    it -- byte-identical. Uses its OWN `today` for the snapshot
    (deliberately earlier than the Program's later activity), per the
    lesson that a shared `today` makes in-progress days read as total
    failures."""

    def test_pre_program_window_is_byte_identical(self, conn: sqlite3.Connection):
        pre_program_start = date(2026, 9, 7)
        program_start = date(2026, 10, 1)
        snapshot_today = date(2026, 9, 28)  # strictly after the window, before the Program

        habit_id = _daily_gym_habit(conn, pre_program_start)
        for offset in range(5):
            # ⚠️ Fix pass (LOW): offset 2 is a deliberate MISS, not a
            # Completion -- the original fixture completed every day,
            # which made `before_forgone`/`after_forgone` both compare
            # `0 == 0`, a comparison that cannot fail no matter what this
            # window's Forgone folding does. A real miss gives the window
            # a genuine nonzero Forgone figure to keep byte-identical.
            if offset == 2:
                continue
            d = pre_program_start + timedelta(days=offset)
            log_completion(conn, habit_id, d, d, source=Source.SCRIPT)
        window_since, window_until = pre_program_start, pre_program_start + timedelta(days=4)

        before_growth = growth(conn, window_since, window_until, snapshot_today)
        before_forgone = forgone(conn, window_since, window_until, snapshot_today)

        # ⚠️ Established AT `program_start` -- strictly after the window
        # -- not the module default `_ESTABLISHED` (2020): a Program
        # "active" since before the window would make every pre-Program
        # day in it read "Program active, no Session" and grade to zero,
        # which is exactly the bug this test exists to catch, not the
        # fixture's own mistake to reproduce.
        program_id = _linked_program(conn, habit_id, target_sets=10, established=program_start)
        # Real training activity, but entirely AFTER the snapshot window
        # and after `snapshot_today` -- must not leak backward into it.
        _open_and_log(conn, program_id, program_start, logged_sets=3)

        after_growth = growth(conn, window_since, window_until, snapshot_today)
        after_forgone = forgone(conn, window_since, window_until, snapshot_today)

        assert after_growth == before_growth
        assert after_forgone == before_forgone
        assert before_growth > 0  # the fixture has something at stake
        assert before_forgone > 0  # ⚠️ and so does the miss -- not a 0 == 0 comparison


class TestNPerWeekShortfallHeadlineSurvives:
    """Fix pass (H1): an n_per_week FAILED week's shortfall units are
    booked by `fold_habit_economy` at `period.end` (a period BOUNDARY),
    not at any specific completion date. `_explain_habit` used to ask
    Completeness for that boundary day regardless, read `0` (no Session
    there -- nobody trained that day), and printed the single-session
    "Session not logged for this gym day" over a two-visit-missed,
    per-period shortfall. ⚠️ The live Gym Habit is n_per_week, so this
    was the dominant shape, not an edge case."""

    def test_two_missed_visits_name_the_period_shortfall_not_a_session(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Monday, anchors the week [Mon..Sun]
        week_end = start + timedelta(days=6)  # Sunday -- `period.end`
        as_of = week_end + timedelta(days=1)  # the week must be CLOSED

        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=3
        )
        program_id = _linked_program(conn, habit_id, target_sets=5)
        # Only Monday is completed AND fully trained -- 1 of 3 required
        # completions this week, a FAILED week. The shortfall (2 units)
        # is booked at `week_end` (Sunday), a day with no Completion and
        # no Session of its own.
        log_completion(conn, habit_id, start, start, source=Source.SCRIPT)
        _open_and_log(conn, program_id, start, logged_sets=5)

        reasons = explain_forgone(conn, week_end, week_end, as_of)
        assert len(reasons) == 1
        assert reasons[0].units == 2
        assert reasons[0].headline == "2 required completions not logged for this period."
        assert "Session not logged" not in reasons[0].headline


class TestNPerWeekCompletenessForgoneIsDatedAtTheCompletion:
    """M1: the Completeness Forgone twin for an n_per_week Habit must be
    dated at the ACTUAL completion day, never at `period.end` -- ticket
    109's own test 1 only asserts this date in the WEEKDAY_SET fixture,
    where the two are identical by construction, so mutating
    `economy_habit_units.py`'s n_per_week branch to book the shortfall at
    `period.end` instead passed the whole suite green."""

    def test_the_forgone_twin_is_dated_at_the_completion_not_the_period_end(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 3)  # Monday
        week_end = start + timedelta(days=6)  # Sunday -- `period.end`
        wed = start + timedelta(days=2)
        as_of = week_end + timedelta(days=1)

        habit_id = create_habit(
            conn, _area_id(conn), "Gym", ScheduleKind.N_PER_WEEK, start, n_per_week=1
        )
        program_id = _linked_program(conn, habit_id, target_sets=10)
        log_completion(conn, habit_id, wed, wed, source=Source.SCRIPT)
        _open_and_log(conn, program_id, wed, logged_sets=5)  # half-finished -> MET, partial

        fold = fold_habit_economy(conn, habit_id, as_of)
        assert len(fold.forgone) == 1
        assert fold.forgone[0].on == wed
        assert fold.forgone[0].on != week_end
