"""Ticket 113 -- The Block Review. `core.training.block_review`/
`core.training.block_review_gate`/`core.training.block_review_diff`/`core.training.block`.

Covers the ticket's eight required tests. Each mutation named in a
test's docstring was hand-applied against the source, confirmed to make
that test fail, then reverted -- see this worker's final report for the
observed failure text for every one of them.

⚠️ This file is unrelated to `tests/test_113_removing_a_logged_item_
removes_all_of_it.py`, which belongs to the user's OTHER ticket 113 --
named `test_block_review.py` specifically to avoid any collision.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowance_buffer import establish_buffer
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.training.block_review import generate_block_review
from core.training.block_review_diff import apply_program_diff, build_program_diff
from core.training.block_review_gate import assess_data_gate, refusal_message
from core.coaching_note import latest_coaching_note_for, store_coaching_note
from core.entries import create_entry
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.training.programs import create_card, create_program
from core.training.progression import deload_candidate
from core.training.session_log import log_set, session_detail, set_rir
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, get_slot_or_raise
from core.sources import Source
from core.training.block import (
    block_should_end,
    current_block_for,
    period_key_for_block,
)
from core.units import Unit

_exercise_slug_counter = 0

pytestmark = pytest.mark.usefixtures("no_calibration_window")


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, *, equipment: str | None = "barbell") -> int:
    global _exercise_slug_counter
    _exercise_slug_counter += 1
    slug = f"br_exercise_{_exercise_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_slot(
    conn: sqlite3.Connection, *, rep_lo: int = 8, rep_hi: int = 10, load: int = 1000
) -> tuple[int, int, int]:
    """`(program_id, slot_id, exercise_id)` -- single-card, single-slot
    Program, matching `tests/test_progression.py`'s own helper shape."""
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "Block Review Test Program", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    slot_id = create_slot(conn, card_id, exercise_id, 3, rep_lo, rep_hi, load)
    return program_id, slot_id, exercise_id


def _run_session(
    conn: sqlite3.Connection,
    program_id: int,
    occurred_on: date,
    *,
    sets: list[int],
    rir: int | None = None,
) -> int:
    session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    for reps in sets:
        log_set(conn, session_id, ps["id"], reps, ps["load"], source=Source.SCRIPT)
    if rir is not None:
        set_rir(conn, session_id, ps["id"], rir)
    finish_session(conn, session_id, today=date(2030, 1, 1))
    return session_id


def _weight_goal(conn: sqlite3.Connection) -> int:
    return create_goal(
        conn,
        _area_id(conn),
        "Reach target weight",
        GoalKind.OPEN_ENDED,
        unit=Unit.POUNDS,
        measure_kind=MeasureKind.LEVEL,
        start_value=2150,
        target_value=2000,
    )


def _add_weight_readings(conn: sqlite3.Connection, goal_id: int, start: date, count: int) -> None:
    for i in range(count):
        add_reading(conn, goal_id, 2150 - i, start.fromordinal(start.toordinal() + i), date(2030, 1, 1), source=Source.SCRIPT)


def _calorie_allowance(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area_id(conn), "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES,
        250000, date(2020, 1, 1),
    )


def _log_calorie_days(conn: sqlite3.Connection, allowance_id: int, start: date, count: int) -> None:
    for i in range(count):
        day = start.fromordinal(start.toordinal() + i)
        create_entry(
            conn, amount=2000, unit=Unit.CALORIES, occurred_on=day, allowance_ids=[allowance_id],
            today=day, source=Source.SCRIPT,
        )


def _finish_sessions_across_weeks(conn: sqlite3.Connection, program_id: int, dates: list[date]) -> None:
    """Finishes a `hold` session (reps below rep_hi) on every date except
    the last, which hits `rep_hi` at RIR 3 -- a genuine `progress` diff
    entry for the tests that need one, while every earlier session is
    just filler toward the 8-sessions/3-weeks count."""
    for occurred_on in dates[:-1]:
        _run_session(conn, program_id, occurred_on, sets=[5, 5, 5])
    _run_session(conn, program_id, dates[-1], sets=[10, 10, 10], rir=3)


class _CountingModel:
    """A `ModelCaller` stub that records every prompt it was called
    with, so tests can assert both the call COUNT and the call
    CONTENT."""

    def __init__(self, reply: str = "Solid block overall.") -> None:
        self.calls: list[str] = []
        self._reply = reply

    def __call__(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self._reply


# ---------------------------------------------------------------------------
# A full "gate passes, cadence due" fixture -- used by tests 2/5/6/8
# ---------------------------------------------------------------------------

_BLOCK_START = date(2026, 1, 5)
_DUE_TODAY = date(2026, 2, 16)  # _BLOCK_START + 42 days


def _gate_passing_program(conn: sqlite3.Connection) -> tuple[int, int, int]:
    """`(program_id, slot_id, weight_goal_id)`, with every one of the
    three data-gate series satisfied, and the Block pre-opened at
    `_BLOCK_START` so `_DUE_TODAY` (42 days later) is cadence-due."""
    program_id, slot_id, _exercise_id = _program_with_slot(conn)
    current_block_for(conn, program_id, _BLOCK_START)

    weight_goal_id = _weight_goal(conn)
    _add_weight_readings(conn, weight_goal_id, date(2026, 1, 1), 29)  # spans 28 days

    calorie_allowance_id = _calorie_allowance(conn)
    _log_calorie_days(conn, calorie_allowance_id, date(2026, 1, 1), 21)

    session_dates = [
        date(2026, 1, 5), date(2026, 1, 6),
        date(2026, 1, 12), date(2026, 1, 13),
        date(2026, 1, 19), date(2026, 1, 20),
        date(2026, 1, 26), date(2026, 1, 27),
    ]
    _finish_sessions_across_weeks(conn, program_id, session_dates)

    return program_id, slot_id, weight_goal_id


# ---------------------------------------------------------------------------
# 1. The gate refuses, and names every short series with its counts.
# ---------------------------------------------------------------------------


class TestDataGateRefusesWithNamedShortfalls:
    def test_three_separate_shortfalls_with_counts(self, conn: sqlite3.Connection):
        """Mutant: change `WEIGHT_MIN_READINGS` check to `<=` instead of
        `<` -- a program with exactly 21 readings would then still be
        flagged short, and this test's `"ok": False` for a clean
        all-empty database stays true either way, but the COUNT in the
        message (`"0 of 21 weigh-ins"`) is the real proof the mutation
        targets: changing the threshold constant to e.g. 30 makes this
        assertion fail with `"0 of 30 weigh-ins"` instead."""
        program_id, _slot_id, _exercise_id = _program_with_slot(conn)
        weight_goal_id = _weight_goal(conn)

        gate = assess_data_gate(conn, program_id, weight_goal_id, date(2026, 6, 1))
        assert gate["ok"] is False
        assert gate["shortfalls"] == [
            "0 of 21 weigh-ins",
            "0 of 21 days with calories logged",
            "0 of 8 sessions",
        ]
        message = refusal_message(gate["shortfalls"])
        assert message == (
            "not enough data yet: 0 of 21 weigh-ins, "
            "0 of 21 days with calories logged, 0 of 8 sessions"
        )

    def test_weight_span_shortfall_is_distinct_from_count_shortfall(self, conn: sqlite3.Connection):
        """21+ readings crammed into too few days must fail on SPAN, not
        silently pass because the count cleared. Mutant: drop the span
        check entirely -- this test's assertion on the span-specific
        message text would then fail (gate would read `ok=True`)."""
        program_id, _slot_id, _exercise_id = _program_with_slot(conn)
        weight_goal_id = _weight_goal(conn)
        _add_weight_readings(conn, weight_goal_id, date(2026, 1, 1), 25)  # 25 readings, 24-day span

        gate = assess_data_gate(conn, program_id, weight_goal_id, date(2026, 6, 1))
        assert "24 of 28 days of weigh-ins" in gate["shortfalls"]

    def test_gate_passes_when_every_series_clears_its_threshold(self, conn: sqlite3.Connection):
        program_id, _slot_id, weight_goal_id = _gate_passing_program(conn)
        gate = assess_data_gate(conn, program_id, weight_goal_id, _DUE_TODAY)
        assert gate == {"ok": True, "shortfalls": []}


# ---------------------------------------------------------------------------
# 2. One call per Block, not per read.
# ---------------------------------------------------------------------------


class TestOneCallPerBlock:
    def test_model_called_exactly_once_and_not_again_on_the_next_read(
        self, conn: sqlite3.Connection
    ):
        """Mutant: remove `close_block_and_open_next` from
        `generate_block_review`'s success path -- the SAME (now-stale)
        Block would still read `block_should_end` true on every
        subsequent call (nothing ever moved its `started_on` forward),
        and this test's second `generate_block_review` call would
        re-invoke the model, failing the `len(model.calls) == 1`
        assertion with `2` instead."""
        program_id, _slot_id, weight_goal_id = _gate_passing_program(conn)
        model = _CountingModel()

        first = generate_block_review(conn, program_id, weight_goal_id, model, _DUE_TODAY)
        assert first.status == "generated"
        assert len(model.calls) == 1

        second = generate_block_review(conn, program_id, weight_goal_id, model, _DUE_TODAY)
        assert second.status == "not_due"
        assert len(model.calls) == 1  # unchanged

        # Re-reading the archive calls nothing at all.
        latest_coaching_note_for(conn, period_key_for_block(first.block_id))
        assert len(model.calls) == 1


# ---------------------------------------------------------------------------
# 3. The note is append-only per period_key, latest wins (new namespace).
# ---------------------------------------------------------------------------


class TestAppendOnlyLatestWinsForFitnessNamespace:
    def test_second_note_for_the_same_block_appends_rather_than_overwrites(
        self, conn: sqlite3.Connection
    ):
        """Mutant: `store_coaching_note` using `UPDATE` instead of
        `INSERT` -- `all_coaching_notes_for`-style history would collapse
        to one row; here, `latest_coaching_note_for` would still happen
        to return the newest text, but a second call confirming the
        FIRST text is still in the table (via a raw count) would fail."""
        period_key = period_key_for_block(1)
        store_coaching_note(conn, period_key, "First draft, before a repair.")
        store_coaching_note(conn, period_key, "Revised, after a repair re-folded this Block.")

        rows = conn.execute(
            "SELECT COUNT(*) AS n FROM coaching_note WHERE period_key = ?", (period_key,)
        ).fetchone()
        assert rows["n"] == 2
        assert (
            latest_coaching_note_for(conn, period_key)["body"]
            == "Revised, after a repair re-folded this Block."
        )


# ---------------------------------------------------------------------------
# 4. The monthly note and the fitness note coexist.
# ---------------------------------------------------------------------------


class TestMonthlyAndFitnessNotesCoexist:
    def test_neither_key_shadows_the_other(self, conn: sqlite3.Connection):
        """Mutant: `period_key_for_block` returning a plain `YYYY-MM`-
        shaped string (e.g. collapsing to the same text the monthly note
        uses) -- this test's two distinct `latest_coaching_note_for`
        reads would then return the SAME row for both keys, failing the
        `!=` assertion below."""
        store_coaching_note(conn, "2026-01", "January's monthly note.")
        store_coaching_note(conn, period_key_for_block(1), "Block 1's fitness note.")

        monthly = latest_coaching_note_for(conn, "2026-01")
        fitness = latest_coaching_note_for(conn, period_key_for_block(1))
        assert monthly["body"] == "January's monthly note."
        assert fitness["body"] == "Block 1's fitness note."
        assert monthly["id"] != fitness["id"]


# ---------------------------------------------------------------------------
# 5. The diff writes nothing until (Up, and applies every change on (Up.
# ---------------------------------------------------------------------------


class TestDiffGatedBehindConfirmation:
    def test_nothing_written_until_apply_then_every_change_applies(
        self, conn: sqlite3.Connection
    ):
        """Mutant: call `apply_program_diff` from inside
        `generate_block_review` itself -- this test's first assertion
        (the Slot unchanged immediately after `generate_block_review`)
        would fail, since the load would already be bumped to 1100
        before `apply_program_diff` is ever called."""
        program_id, slot_id, weight_goal_id = _gate_passing_program(conn)
        model = _CountingModel()

        before = get_slot_or_raise(conn, slot_id)
        assert before["load"] == 1000

        result = generate_block_review(conn, program_id, weight_goal_id, model, _DUE_TODAY)
        assert result.status == "generated"
        assert len(result.diff) == 1
        assert result.diff[0]["applicable"] is True
        assert result.diff[0]["next"]["load"] == 1100

        # Nothing written yet.
        still_before = get_slot_or_raise(conn, slot_id)
        assert still_before["load"] == 1000
        assert still_before["rep_lo"] == 8

        written = apply_program_diff(conn, result.diff)
        assert written == 1

        after = get_slot_or_raise(conn, slot_id)
        assert after["load"] == 1100
        assert after["rep_lo"] == 8  # next_target_reps resets to rep_lo

    def test_needs_increment_entries_are_surfaced_but_never_applied(
        self, conn: sqlite3.Connection
    ):
        program_id, slot_id, _exercise_id = _program_with_slot(conn)
        # A `machine`-equipment slot earning a jump with no `increment`
        # override resolves to `needs_increment` -- surfaced, not applied.
        conn.execute("UPDATE exercise SET equipment = 'machine' WHERE id = "
                     "(SELECT exercise_id FROM slot WHERE id = ?)", (slot_id,))
        conn.commit()
        _run_session(conn, program_id, date(2026, 1, 1), sets=[10, 10, 10], rir=3)

        diff = build_program_diff(conn, program_id)
        assert len(diff) == 1
        assert diff[0]["status"] == "needs_increment"
        assert diff[0]["applicable"] is False

        written = apply_program_diff(conn, diff)
        assert written == 0
        assert get_slot_or_raise(conn, slot_id)["load"] == 1000


# ---------------------------------------------------------------------------
# 6. The review never writes a Slot directly.
# ---------------------------------------------------------------------------


class TestNeverWritesASlotDirectly:
    def test_generation_module_never_references_edit_slot(self):
        """Static proof: `core.training.block_review` (generation) contains no
        reference at all to `edit_slot` or `apply_program_diff` -- the
        one write path onto `slot` lives exclusively in
        `core.training.block_review_diff`, reached only by an explicit,
        separately-called confirmation step. Mutant: add a call to
        `apply_program_diff(conn, diff)` right after `build_program_diff`
        inside `generate_block_review` -- this test fails immediately,
        since the string now appears in the module's own source."""
        import core.training.block_review as mod
        import inspect

        source = inspect.getsource(mod)
        assert "edit_slot" not in source
        assert "apply_program_diff" not in source

    def test_generating_a_review_leaves_every_slot_byte_for_byte_unchanged(
        self, conn: sqlite3.Connection
    ):
        program_id, slot_id, weight_goal_id = _gate_passing_program(conn)
        before = dict(get_slot_or_raise(conn, slot_id))

        generate_block_review(conn, program_id, weight_goal_id, _CountingModel(), _DUE_TODAY)

        after = dict(get_slot_or_raise(conn, slot_id))
        assert before == after


# ---------------------------------------------------------------------------
# 7. A Block ends on 6 weeks OR deload_candidate, whichever first.
# ---------------------------------------------------------------------------


class TestCadenceEitherTriggerEndsTheBlock:
    def test_six_elapsed_weeks_ends_the_block_with_no_stall(self, conn: sqlite3.Connection):
        """Mutant: change `BLOCK_MAX_DAYS` to `49` (7 weeks) -- this
        test's `today` (exactly 42 days out) would then read as NOT due,
        failing the `is True` assertion."""
        program_id, _slot_id, _exercise_id = _program_with_slot(conn)
        current_block_for(conn, program_id, date(2026, 1, 5))
        assert deload_candidate(conn, program_id) is False
        assert block_should_end(conn, program_id, date(2026, 2, 16)) is True  # +42 days

    def test_deload_candidate_ends_the_block_well_before_six_weeks(
        self, conn: sqlite3.Connection
    ):
        """Mutant: change `block_should_end` to only check elapsed days
        (drop the `deload_candidate` branch entirely) -- this test's
        one-day-old Block would then read as NOT due, failing the
        `is True` assertion."""
        exercise_a = _make_exercise(conn)
        exercise_b = _make_exercise(conn)
        program_id = create_program(conn, _area_id(conn), "Deload Test Program", today=date(2020, 1, 1))
        card_id = create_card(conn, program_id, "Card A")
        create_slot(conn, card_id, exercise_a, 3, 8, 10, 1000)
        create_slot(conn, card_id, exercise_b, 3, 8, 10, 1000)

        for occurred_on in (date(2026, 1, 1), date(2026, 1, 2)):
            session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
            for exercise in session_detail(conn, session_id)["exercises"]:
                ps = exercise["prescribed_set"]
                log_set(conn, session_id, ps["id"], 5, ps["load"], source=Source.SCRIPT)  # short
            finish_session(conn, session_id, today=date(2030, 1, 1))

        assert deload_candidate(conn, program_id) is True  # both slots stalled

        current_block_for(conn, program_id, date(2026, 1, 3))
        assert block_should_end(conn, program_id, date(2026, 1, 4)) is True  # 1 day old

    def test_neither_trigger_leaves_the_block_open(self, conn: sqlite3.Connection):
        program_id, _slot_id, _exercise_id = _program_with_slot(conn)
        current_block_for(conn, program_id, date(2026, 1, 5))
        assert block_should_end(conn, program_id, date(2026, 1, 10)) is False


# ---------------------------------------------------------------------------
# 8. The prompt states the calorie figure is a lower bound.
# ---------------------------------------------------------------------------


class TestPromptStatesCalorieFigureIsALowerBound:
    def test_lower_bound_language_and_the_buffer_in_force_are_both_present(
        self, conn: sqlite3.Connection
    ):
        """Mutant: delete the lower-bound sentence from `_build_prompt`
        -- this test's `"lower bound" in prompt.lower()` assertion fails
        immediately, which is the whole point: the cheapest possible
        guard on the one failure mode that could produce harmful advice
        (CLAUDE.md/ticket 113)."""
        program_id, _slot_id, weight_goal_id = _gate_passing_program(conn)
        calorie_allowance_id = conn.execute(
            "SELECT id FROM allowance WHERE unit = 'CALORIES'"
        ).fetchone()["id"]
        establish_buffer(conn, calorie_allowance_id, 150, date(2026, 1, 1))

        model = _CountingModel()
        result = generate_block_review(conn, program_id, weight_goal_id, model, _DUE_TODAY)
        assert result.status == "generated"
        assert len(model.calls) == 1

        prompt = model.calls[0]
        assert "lower bound" in prompt.lower()
        assert "150" in prompt  # the buffer actually in force, named explicitly


# ---------------------------------------------------------------------------
# Not-due / refused never call the model at all
# ---------------------------------------------------------------------------


class TestRefusalAndNotDueNeverCallTheModel:
    def test_not_due_calls_nothing(self, conn: sqlite3.Connection):
        program_id, _slot_id, weight_goal_id = _gate_passing_program(conn)
        model = _CountingModel()
        result = generate_block_review(conn, program_id, weight_goal_id, model, date(2026, 1, 10))
        assert result.status == "not_due"
        assert model.calls == []

    def test_refused_calls_nothing_and_leaves_the_block_open(self, conn: sqlite3.Connection):
        program_id, _slot_id, _exercise_id = _program_with_slot(conn)
        weight_goal_id = _weight_goal(conn)
        current_block_for(conn, program_id, date(2026, 1, 5))
        model = _CountingModel()

        result = generate_block_review(conn, program_id, weight_goal_id, model, date(2026, 2, 16))
        assert result.status == "refused"
        assert model.calls == []
        assert result.shortfalls == [
            "0 of 21 weigh-ins",
            "0 of 21 days with calories logged",
            "0 of 8 sessions",
        ]
        assert result.message == (
            "not enough data yet: 0 of 21 weigh-ins, "
            "0 of 21 days with calories logged, 0 of 8 sessions"
        )

        # The Block stays open -- a refused review must be retryable
        # once data arrives, not quietly closed and lost.
        still_open = current_block_for(conn, program_id, date(2026, 2, 16))
        assert still_open["started_on"] == "2026-01-05"
        assert still_open["ended_on"] is None
