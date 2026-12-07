"""Parsing a model's raw JSON response into a validated `Operation` list
(04 D1). Split out of `bot_ops.classifier` for the file-size convention.

Every function here raises (`ValueError`/`TypeError`/`KeyError`/
`json.JSONDecodeError`) on anything malformed -- `bot_ops.classifier.
classify_message` catches that whole set and treats it as one failed
attempt, retrying rather than crashing. An id that doesn't belong to the
live `ClassifierContext` (an Area, Habit, Allowance or measured Goal the
model invented or misremembered) is exactly as invalid as broken JSON --
both are "the model did not do what the prompt asked", so both retry the
same way.
"""
from __future__ import annotations

import json
from datetime import date
from fractions import Fraction

from bot_ops.classifier_prompt import ClassifierContext
from bot_ops.ids import EntityTable, parse_ref, table_id
from bot_ops.open_tasks import parse_task_done, valid_candidates
from bot_ops.operations import (
    FreezeOperation,
    ActionOperation,
    ActionVerb,
    CommitmentKind,
    CompletionOperation,
    CreateOperation,
    EntryOperation,
    FoodOperation,
    ItemOperation,
    Operation,
    ReadingOperation,
)
from core.allowances import AllowancePeriod, Direction
from core.habits import ScheduleKind
from core.items import Kind as ItemKind
from core.units import Unit


def parse_response(context: ClassifierContext, raw: str) -> list[Operation]:
    payload = json.loads(raw)
    if not isinstance(payload, dict) or "operations" not in payload:
        raise ValueError("response missing an 'operations' key")
    raw_ops = payload["operations"]
    if not isinstance(raw_ops, list):
        raise TypeError("'operations' must be a list")

    area_ids = {a["id"] for a in context.areas}
    habit_ids = {h["id"] for h in context.habits}
    allowance_ids = {a["id"] for a in context.allowances}
    goal_units = {g["id"]: g["unit"] for g in context.measured_goals}
    open_ids = {t["id"] for t in context.open_tasks}
    # ⚠️ A `task_done` whose nominations all fail the live check parses to
    # None and is dropped, never refused (ticket 74 D3).
    parsed = (_parse_one(op, area_ids, habit_ids, allowance_ids, goal_units, open_ids) for op in raw_ops)
    return [op for op in parsed if op is not None]


def _parse_one(  # noqa: PLR0913 -- one id set per list in the prompt
    op: object, area_ids: set[int], habit_ids: set[int], allowance_ids: set[int],
    goal_units: dict[int, str], open_ids: set[int],
) -> Operation | None:
    if not isinstance(op, dict):
        raise TypeError("each operation must be a JSON object")
    op_type = op.get("type")

    if op_type == "item":
        return _parse_item(op, area_ids, open_ids)
    if op_type == "task_done":
        return parse_task_done(op, open_ids)
    if op_type == "entry":
        return _parse_entry(op, allowance_ids)
    if op_type == "completion":
        return _parse_completion(op, habit_ids)
    if op_type == "reading":
        return _parse_reading(op, goal_units)
    if op_type == "action":
        return _parse_action(op)
    if op_type == "create":
        return _parse_create(op, area_ids)
    if op_type == "food":
        return _parse_food(op)
    if op_type == "freeze":
        return _parse_freeze(op)
    raise ValueError(f"unknown operation type {op_type!r}")


def _parse_freeze(op: dict) -> FreezeOperation:
    """⚠️ Validates the date HERE and refuses anything else, rather than
    letting a malformed day reach `core.day_freeze`. The classifier is a
    boundary, and CLAUDE.md's rule is that an off-list value never reaches
    storage.

    ⚠️ `freeze` must be a real bool, not truthy. The difference between
    freezing a day and un-freezing one is this single field, and a string
    "false" is truthy in Python -- which would silently invert the act.
    """
    day = str(op["day"]).strip()
    date.fromisoformat(day)  # raises ValueError on anything malformed
    freeze = op.get("freeze", True)
    if not isinstance(freeze, bool):
        raise ValueError(f"freeze must be a boolean, got {freeze!r}")
    reason = op.get("reason")
    reason = str(reason).strip() if reason else None
    return FreezeOperation(day=day, freeze=freeze, reason=reason or None)


def _parse_item(op: dict, area_ids: set[int], open_ids: set[int]) -> ItemOperation:
    item_kind = ItemKind(op["item_kind"])  # raises ValueError if off-enum
    body = str(op["body"]).strip()
    if not body:
        raise ValueError("item body must not be empty")
    area_id = op.get("area_id")
    if area_id is not None:
        area_id = int(area_id)
        if area_id not in area_ids:
            raise ValueError(f"area_id {area_id} is not a live, offerable Area")
    due_date = op.get("due_date")
    if due_date is not None:
        date.fromisoformat(due_date)  # raises ValueError if not a real ISO date
    return ItemOperation(
        item_kind=item_kind.value, body=body, area_id=area_id, due_date=due_date,
        repeat_of=valid_candidates(op.get("repeat_of"), open_ids),
    )


def _parse_entry(op: dict, allowance_ids: set[int]) -> EntryOperation:
    unit = Unit(op["unit"])
    amount = unit.parse(str(op["amount"]))
    occurred_on = op["occurred_on"]
    date.fromisoformat(occurred_on)
    raw_ids = op.get("allowance_ids", [])
    resolved_ids = tuple(table_id(i, EntityTable.ALLOWANCE) for i in raw_ids)
    for allowance_id in resolved_ids:
        if allowance_id not in allowance_ids:
            raise ValueError(f"allowance_id {allowance_id} is not a live Allowance")
    candidate_names = tuple(str(n) for n in op.get("candidate_names", []))
    note = op.get("note")
    return EntryOperation(
        amount=amount, unit=unit.value, occurred_on=occurred_on,
        allowance_ids=resolved_ids, candidate_names=candidate_names, note=note,
    )


def _parse_completion(op: dict, habit_ids: set[int]) -> CompletionOperation:
    habit_id = op.get("habit_id")
    if habit_id is not None:
        habit_id = table_id(habit_id, EntityTable.HABIT)
        if habit_id not in habit_ids:
            raise ValueError(f"habit_id {habit_id} is not a live Habit")
    habit_name = str(op["habit_name"]).strip()
    if not habit_name:
        raise ValueError("habit_name must not be empty")
    completed_on = op["completed_on"]
    date.fromisoformat(completed_on)
    return CompletionOperation(habit_id=habit_id, habit_name=habit_name, completed_on=completed_on)


def _parse_reading(op: dict, goal_units: dict[int, str]) -> ReadingOperation:
    goal_id = table_id(op["goal_id"], EntityTable.GOAL)
    if goal_id not in goal_units:
        raise ValueError(f"goal_id {goal_id} is not a live Measured Goal")
    unit = Unit(goal_units[goal_id])
    amount = unit.parse(str(op["amount"]))
    occurred_on = op["occurred_on"]
    date.fromisoformat(occurred_on)
    goal_name = str(op.get("goal_name", "")).strip()
    note = op.get("note")
    return ReadingOperation(goal_id=goal_id, amount=amount, occurred_on=occurred_on, goal_name=goal_name, note=note)


def _parse_food(op: dict) -> FoodOperation:
    """No id-list to validate against here (unlike entry/completion/
    reading) -- a food name resolves against the food table only at
    *execute* time (D1/D3: the classifier never sees that table). Only
    shape-validates: a non-empty name, a quantity that parses as an exact
    decimal (never a float), and a real ISO date."""
    food_name = str(op["food_name"]).strip()
    if not food_name:
        raise ValueError("food_name must not be empty")
    quantity = str(op["quantity"]).strip()
    try:
        parsed_quantity = Fraction(quantity)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"quantity {quantity!r} is not a valid decimal") from exc
    if parsed_quantity <= 0:
        raise ValueError(f"quantity {quantity!r} must be positive")
    occurred_on = op["occurred_on"]
    date.fromisoformat(occurred_on)
    return FoodOperation(food_name=food_name, quantity=quantity, occurred_on=occurred_on)


def _parse_action(op: dict) -> ActionOperation:
    verb = ActionVerb(op["verb"])
    ref = parse_ref(str(op["ref"]))
    argument = op.get("argument")
    reason = op.get("reason")
    return ActionOperation(verb=verb, ref=ref, argument=argument, reason=reason)


# ---------------------------------------------------------------------------
# create -- LVTM-0029
# ---------------------------------------------------------------------------

# A Habit schedules by weekday-set or N-per-WEEK; there is no N-per-day
# (`core.habits.ScheduleKind`). A model asked for "3 times a day" that
# cannot express it has one tempting wrong move available -- multiply up
# to 21/week -- and the result is a *permanent*, unfixable schedule
# (LVTM-0024: archive-and-recreate is the only edit). Refusing above 7
# costs a legitimate twice-a-day habit an Unclassified round-trip;
# accepting silently costs an irreversible wrong one. LVTM-0029 rule 5.
_MAX_N_PER_WEEK = 7


def _parse_create(op: dict, area_ids: set[int]) -> CreateOperation:
    commitment_kind = CommitmentKind(op["commitment_kind"])  # off-enum -> ValueError

    name = str(op["name"]).strip()
    if not name:
        raise ValueError("a commitment's name must not be empty")

    # ⚠️ Required, never defaulted to Unsorted -- LVTM-0029 rule 4.
    area_id = op.get("area_id")
    if area_id is None:
        raise ValueError(
            f"a {commitment_kind.value} needs an Area -- there is no Unsorted "
            "fallback for a commitment, only for a capture"
        )
    area_id = int(area_id)
    if area_id not in area_ids:
        raise ValueError(f"area_id {area_id} is not a live, offerable Area")

    if commitment_kind is CommitmentKind.HABIT:
        return _parse_create_habit(op, name, area_id)
    if commitment_kind is CommitmentKind.ALLOWANCE:
        return _parse_create_allowance(op, name, area_id)
    return CreateOperation(commitment_kind=commitment_kind, name=name, area_id=area_id)


def _parse_create_habit(op: dict, name: str, area_id: int) -> CreateOperation:
    schedule_kind = ScheduleKind(op["schedule_kind"])  # off-enum -> ValueError

    weekdays: tuple[int, ...] = ()
    n_per_week: int | None = None

    if schedule_kind is ScheduleKind.WEEKDAY_SET:
        raw = op.get("weekdays")
        if not isinstance(raw, list) or not raw:
            raise ValueError("a weekday_set Habit needs a non-empty `weekdays` list")
        weekdays = tuple(sorted({int(d) for d in raw}))
        if any(d < 0 or d > 6 for d in weekdays):
            raise ValueError("weekdays must be ints 0-6 (Mon=0..Sun=6)")
    else:
        raw_n = op.get("n_per_week")
        if raw_n is None:
            raise ValueError("an n_per_week Habit needs `n_per_week`")
        n_per_week = int(raw_n)
        if n_per_week < 1:
            raise ValueError("n_per_week must be at least 1")
        if n_per_week > _MAX_N_PER_WEEK:
            raise ValueError(
                f"n_per_week {n_per_week} exceeds {_MAX_N_PER_WEEK} -- a per-DAY "
                "cadence is an Allowance with direction=floor, period=day, "
                "unit=COUNT, not a Habit (a Habit has no N-per-day schedule)"
            )

    return CreateOperation(
        commitment_kind=CommitmentKind.HABIT,
        name=name,
        area_id=area_id,
        schedule_kind=schedule_kind.value,
        weekdays=weekdays,
        n_per_week=n_per_week,
    )


def _parse_create_allowance(op: dict, name: str, area_id: int) -> CreateOperation:
    direction = Direction(op["direction"])  # off-enum -> ValueError
    period = AllowancePeriod(op["period"])  # off-enum -> ValueError
    unit = Unit(op["unit"])  # off-enum -> ValueError

    raw_amount = op.get("amount")
    if raw_amount is None:
        raise ValueError("an Allowance needs a bound `amount`")
    # Scaled through the Allowance's own Unit, never float() -- LVTM-0007.
    amount = unit.parse(str(raw_amount))
    if amount < 0:
        raise ValueError("an Allowance bound must not be negative")

    return CreateOperation(
        commitment_kind=CommitmentKind.ALLOWANCE,
        name=name,
        area_id=area_id,
        direction=direction.value,
        period=period.value,
        amount=amount,
        unit=unit.value,
    )
