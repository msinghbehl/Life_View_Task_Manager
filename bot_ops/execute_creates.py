"""`CreateOperation` handling -- the confirmation prompt a commitment is
proposed with, and the write that happens only once a human taps ✅
([LVTM-0029](../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)).

Split from `bot_ops.execute_actions` rather than added to it: that module
is about verbs on rows that already exist and is near this project's
~300-line convention, and the two share no logic beyond the
`PendingConfirmation` shape.

⚠️ **`build_create_confirmation`'s prompt is the load-bearing half of
LVTM-0029, not a nicety.** What the web form buys for a permanent field is
the LVTM-0024 warning -- `direction`, `period` and a Habit's
`schedule_kind` can never be edited, so a wrong one means archive and
recreate -- delivered as a banner plus an "I understand" checkbox that
gates Save. Here the ✅ tap *is* that checkbox, which only works if the
prompt first says, in full, what is about to become permanent. A prompt
reading "Create Habit 'Gym'?" would hand the model's guess a rubber stamp
and land LVTM-0009's original objection squarely.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.operations import CommitmentKind, CreateOperation
from bot_ops.receipts import PendingConfirmation, Receipt
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.areas import get_area
from core.goals import GoalKind, create_goal
from core.habits import ScheduleKind, create_habit
from core.units import Unit

_WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# The one line every create prompt carries. Deliberately identical wording
# to `CreateEntityForm`'s own banner, so the two surfaces cannot drift into
# describing the same irreversibility differently.
_PERMANENCE_WARNING = (
    "⚠️ These can't be changed later — a wrong one means archiving this and "
    "starting over."
)


def _area_label(conn: sqlite3.Connection, area_id: int) -> str:
    area = get_area(conn, area_id)
    return area["label"] if area is not None else f"Area #{area_id}"


def _schedule_line(op: CreateOperation) -> str:
    if op.schedule_kind == ScheduleKind.WEEKDAY_SET.value:
        days = " ".join(_WEEKDAY_LABELS[d] for d in op.weekdays)
        return f"Schedule (permanent): {days}"
    return f"Schedule (permanent): {op.n_per_week}× per week"


def build_create_confirmation(
    conn: sqlite3.Connection, op: CreateOperation, proposed_date: date | None = None
) -> PendingConfirmation:
    """A read-only description of the commitment confirming `op` would
    create -- never writes anything. Names every permanent field in full;
    see this module's docstring for why that is required, not cosmetic.

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    area = _area_label(conn, op.area_id)

    if op.commitment_kind is CommitmentKind.HABIT:
        lines = [
            f'Create Habit "{op.name}" in {area}?',
            _schedule_line(op),
            _PERMANENCE_WARNING,
        ]
    elif op.commitment_kind is CommitmentKind.ALLOWANCE:
        unit = Unit(op.unit) if op.unit else Unit.COUNT
        # ⚠️ `Unit.format` is deliberately bare (no symbol or suffix), so the
        # unit is named explicitly here. "Bound: 50.00" does not say *50
        # what*, and an ambiguous figure in the one prompt whose entire job
        # is unambiguous review would defeat the gate.
        bound = f"{unit.format(op.amount)} {unit.value}" if op.amount is not None else "?"
        direction = "Cap (spend down to)" if op.direction == Direction.CAP.value else "Floor (build up to)"
        lines = [
            f'Create Allowance "{op.name}" in {area}?',
            f"Direction (permanent): {direction}",
            f"Period (permanent): per {op.period}",
            f"Bound: {bound}",
            _PERMANENCE_WARNING,
        ]
    else:
        # A Goal created from chat is open-ended and unmeasured -- matching
        # what `CreateEntityForm` itself creates today, so the two surfaces
        # agree. A target date or a measure is added in the web UI, where
        # neither is permanent and both need more than one sentence.
        lines = [
            f'Create Goal "{op.name}" in {area}?',
            "Open-ended, no measure — add a target date or a measure in the web app.",
        ]

    return PendingConfirmation(op, "\n".join(lines), proposed_date=proposed_date)


def confirm_create(conn: sqlite3.Connection, op: CreateOperation, today: date) -> Receipt:
    """Perform the creation `op` names. Reached only from
    `bot_ops.execute.confirm_operation`, i.e. only after a ✅ tap --
    `execute_operations` never calls this."""
    if op.commitment_kind is CommitmentKind.HABIT:
        habit_id = create_habit(
            conn,
            op.area_id,
            op.name,
            ScheduleKind(op.schedule_kind) if op.schedule_kind else ScheduleKind.N_PER_WEEK,
            today,
            weekdays=list(op.weekdays) or None,
            n_per_week=op.n_per_week,
        )
        return Receipt(f'✅ Habit #{habit_id} "{op.name}" created.', "habit", habit_id)

    if op.commitment_kind is CommitmentKind.ALLOWANCE:
        if op.direction is None or op.period is None or op.amount is None or op.unit is None:
            raise ValueError("an Allowance needs direction, period, amount and unit")
        allowance_id = create_allowance(
            conn,
            op.area_id,
            op.name,
            Direction(op.direction),
            AllowancePeriod(op.period),
            Unit(op.unit),
            op.amount,
            today,
        )
        return Receipt(
            f'✅ Allowance #{allowance_id} "{op.name}" created.', "allowance", allowance_id
        )

    goal_id = create_goal(conn, op.area_id, op.name, GoalKind.OPEN_ENDED)
    return Receipt(f'✅ Goal #{goal_id} "{op.name}" created.', "goal", goal_id)
