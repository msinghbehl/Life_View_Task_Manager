"""Ticket 113's nightly wiring -- `notifier_ops.nightly._run_block_reviews`,
called from `run_nightly_checks`. Mirrors `tests/test_block_review.py`'s
own fixtures (same core-level Program/weight-Goal/calorie-Allowance/
Session setup) since this exercises the identical `core.training.block_review
.generate_block_review` path, just reached from the nightly tick instead
of the HTTP surface.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.entries import create_entry
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail, set_rir
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot, get_slot_or_raise
from core.sources import Source
from core.training.block import current_block_for, period_key_for_block
from core.coaching_note import latest_coaching_note_for
from core.units import Unit
from notifier_ops.messages import Keyboard
from notifier_ops.nightly import run_nightly_checks

_exercise_slug_counter = 0


@dataclass
class FakeSender:
    sent: list[tuple[str, Keyboard | None, bool]] = field(default_factory=list)

    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None:
        self.sent.append((text, keyboard, silent))


class _CountingModel:
    def __init__(self, reply: str = "Solid block overall.") -> None:
        self.calls: list[str] = []
        self._reply = reply

    def __call__(self, prompt: str) -> str:
        self.calls.append(prompt)
        return self._reply


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _make_exercise(conn: sqlite3.Connection, *, equipment: str | None = "barbell") -> int:
    global _exercise_slug_counter
    _exercise_slug_counter += 1
    slug = f"nbr_exercise_{_exercise_slug_counter}"
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, ?, 'beginner', '[]', '[]')",
        (slug, slug.replace("_", " ").title(), equipment),
    )
    conn.commit()
    return cursor.lastrowid


def _program_with_slot(conn: sqlite3.Connection) -> tuple[int, int]:
    exercise_id = _make_exercise(conn)
    program_id = create_program(conn, _area_id(conn), "Nightly Block Review Program", today=date(2020, 1, 1))
    card_id = create_card(conn, program_id, "Card A")
    slot_id = create_slot(conn, card_id, exercise_id, 3, 8, 10, 1000)
    return program_id, slot_id


def _run_session(conn: sqlite3.Connection, program_id: int, occurred_on: date, *, sets, rir=None) -> None:
    session_id = open_session(conn, program_id, occurred_on, source=Source.SCRIPT)
    ps = session_detail(conn, session_id)["exercises"][0]["prescribed_set"]
    for reps in sets:
        log_set(conn, session_id, ps["id"], reps, ps["load"], source=Source.SCRIPT)
    if rir is not None:
        set_rir(conn, session_id, ps["id"], rir)
    finish_session(conn, session_id, today=date(2030, 1, 1))


def _weight_goal(conn: sqlite3.Connection) -> int:
    return create_goal(
        conn, _area_id(conn), "Reach target weight", GoalKind.OPEN_ENDED,
        unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=2150, target_value=2000,
    )


def _add_weight_readings(conn: sqlite3.Connection, goal_id: int, start: date, count: int) -> None:
    for i in range(count):
        add_reading(
            conn, goal_id, 2150 - i, start.fromordinal(start.toordinal() + i), date(2030, 1, 1),
            source=Source.SCRIPT,
        )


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
    for occurred_on in dates[:-1]:
        _run_session(conn, program_id, occurred_on, sets=[5, 5, 5])
    _run_session(conn, program_id, dates[-1], sets=[10, 10, 10], rir=3)


_BLOCK_START = date(2026, 1, 5)
_DUE_TODAY = date(2026, 2, 16)  # _BLOCK_START + 42 days


def _gate_passing_program(conn: sqlite3.Connection) -> tuple[int, int]:
    program_id, slot_id = _program_with_slot(conn)
    current_block_for(conn, program_id, _BLOCK_START)

    weight_goal_id = _weight_goal(conn)
    _add_weight_readings(conn, weight_goal_id, date(2026, 1, 1), 29)

    calorie_allowance_id = _calorie_allowance(conn)
    _log_calorie_days(conn, calorie_allowance_id, date(2026, 1, 1), 21)

    session_dates = [
        date(2026, 1, 5), date(2026, 1, 6),
        date(2026, 1, 12), date(2026, 1, 13),
        date(2026, 1, 19), date(2026, 1, 20),
        date(2026, 1, 26), date(2026, 1, 27),
    ]
    _finish_sessions_across_weeks(conn, program_id, session_dates)
    return program_id, slot_id


class TestNightlyGateRefusalIsSilent:
    def test_unmet_gate_sends_nothing_and_logs_no_error(self, conn: sqlite3.Connection):
        """Mutant: have `_run_block_reviews` call `sender.send` whenever
        `generate_block_review` returns `"refused"` -- this test's
        `sender.sent == []` assertion would then fail, since the gate IS
        unmet here (no weight/calorie/session data logged at all)."""
        program_id, _slot_id = _program_with_slot(conn)
        _weight_goal(conn)
        current_block_for(conn, program_id, _BLOCK_START)

        sender = FakeSender()
        model = _CountingModel()
        result = run_nightly_checks(conn, datetime(2026, 2, 16, 3, 0), sender, model)

        assert sender.sent == []
        assert result.block_reviews_generated == 0
        assert len(model.calls) == 0

    def test_no_weight_goal_at_all_is_also_silent(self, conn: sqlite3.Connection):
        _program_with_slot(conn)
        sender = FakeSender()
        model = _CountingModel()
        result = run_nightly_checks(conn, datetime(2026, 2, 16, 3, 0), sender, model)
        assert sender.sent == []
        assert result.block_reviews_generated == 0


class TestNightlyGeneratesSilentlyWhenDueAndGateClears:
    def test_generates_a_note_with_no_push_and_counts_it(self, conn: sqlite3.Connection):
        """Mutant: the gate-passing/due fixture generating but this
        test asserting `sender.sent != []` would be backwards -- the
        REAL mutant this guards against is `_run_block_reviews` wiring
        `sender` into the call at all; dropping the `if result.status ==
        "generated": generated += 1` increment (counting every status)
        would inflate `block_reviews_generated` to a count matching the
        number of Programs regardless of outcome, caught by the `== 1`
        assertion with more than one active Program below."""
        program_id, slot_id = _gate_passing_program(conn)
        # A second, NOT-due Program must not be counted or reviewed.
        _program_with_slot(conn)

        sender = FakeSender()
        model = _CountingModel()
        result = run_nightly_checks(conn, datetime(2026, 2, 16, 3, 0), sender, model)

        assert sender.sent == []
        assert result.block_reviews_generated == 1
        assert len(model.calls) == 1

        note = latest_coaching_note_for(conn, period_key_for_block(1))
        assert note is not None
        assert note["body"] == "Solid block overall."

        # The nightly tick never applies the diff -- only `apply`
        # (behind the user's own ✅) ever reaches a Slot.
        assert get_slot_or_raise(conn, slot_id)["load"] == 1000

    def test_running_the_same_tick_twice_calls_the_model_once(self, conn: sqlite3.Connection):
        """Mirrors `core.training.block_review`'s own `TestOneCallPerBlock` --
        calling `run_nightly_checks` again for the SAME due moment must
        not re-invoke the model, because the first call already closed
        the reviewed Block and the fresh one is not due yet."""
        _gate_passing_program(conn)
        sender = FakeSender()
        model = _CountingModel()

        first = run_nightly_checks(conn, datetime(2026, 2, 16, 3, 0), sender, model)
        assert first.block_reviews_generated == 1

        second = run_nightly_checks(conn, datetime(2026, 2, 16, 3, 1), sender, model)
        assert second.block_reviews_generated == 0
        assert len(model.calls) == 1
        assert sender.sent == []


class TestNightlyIgnoresInactivePrograms:
    def test_an_inactive_program_is_never_reviewed(self, conn: sqlite3.Connection):
        from core.training.programs import edit_program

        program_id, _slot_id = _gate_passing_program(conn)
        edit_program(conn, program_id, active=False, today=date(2026, 2, 15))

        sender = FakeSender()
        model = _CountingModel()
        result = run_nightly_checks(conn, datetime(2026, 2, 16, 3, 0), sender, model)

        assert result.block_reviews_generated == 0
        assert len(model.calls) == 0
        assert sender.sent == []
