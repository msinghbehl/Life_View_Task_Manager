"""Parsing a model's raw JSON response into a validated `Operation` list
(04 D1). Split out of `bot_ops.classifier` purely to keep each file
under this project's ~300-line convention.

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

from bot_ops.classifier_prompt import ClassifierContext
from bot_ops.ids import parse_ref
from bot_ops.operations import (
    ActionOperation,
    ActionVerb,
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    Operation,
    ReadingOperation,
)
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

    return [_parse_one(op, area_ids, habit_ids, allowance_ids, goal_units) for op in raw_ops]


def _parse_one(
    op: object,
    area_ids: set[int],
    habit_ids: set[int],
    allowance_ids: set[int],
    goal_units: dict[int, str],
) -> Operation:
    if not isinstance(op, dict):
        raise TypeError("each operation must be a JSON object")
    op_type = op.get("type")

    if op_type == "item":
        return _parse_item(op, area_ids)
    if op_type == "entry":
        return _parse_entry(op, allowance_ids)
    if op_type == "completion":
        return _parse_completion(op, habit_ids)
    if op_type == "reading":
        return _parse_reading(op, goal_units)
    if op_type == "action":
        return _parse_action(op)
    raise ValueError(f"unknown operation type {op_type!r}")


def _parse_item(op: dict, area_ids: set[int]) -> ItemOperation:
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
    return ItemOperation(item_kind=item_kind.value, body=body, area_id=area_id, due_date=due_date)


def _parse_entry(op: dict, allowance_ids: set[int]) -> EntryOperation:
    unit = Unit(op["unit"])
    amount = unit.parse(str(op["amount"]))
    occurred_on = op["occurred_on"]
    date.fromisoformat(occurred_on)
    raw_ids = op.get("allowance_ids", [])
    resolved_ids = tuple(int(i) for i in raw_ids)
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
        habit_id = int(habit_id)
        if habit_id not in habit_ids:
            raise ValueError(f"habit_id {habit_id} is not a live Habit")
    habit_name = str(op["habit_name"]).strip()
    if not habit_name:
        raise ValueError("habit_name must not be empty")
    completed_on = op["completed_on"]
    date.fromisoformat(completed_on)
    return CompletionOperation(habit_id=habit_id, habit_name=habit_name, completed_on=completed_on)


def _parse_reading(op: dict, goal_units: dict[int, str]) -> ReadingOperation:
    goal_id = int(op["goal_id"])
    if goal_id not in goal_units:
        raise ValueError(f"goal_id {goal_id} is not a live Measured Goal")
    unit = Unit(goal_units[goal_id])
    amount = unit.parse(str(op["amount"]))
    occurred_on = op["occurred_on"]
    date.fromisoformat(occurred_on)
    note = op.get("note")
    return ReadingOperation(goal_id=goal_id, amount=amount, occurred_on=occurred_on, note=note)


def _parse_action(op: dict) -> ActionOperation:
    verb = ActionVerb(op["verb"])
    ref = parse_ref(str(op["ref"]))
    argument = op.get("argument")
    reason = op.get("reason")
    return ActionOperation(verb=verb, ref=ref, argument=argument, reason=reason)
