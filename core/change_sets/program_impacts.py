"""The impact each Program line shows (ticket 172 D2), read before and after
on the dry run's copy like every other impact. The Program's Coverage is not
here: it is one line per touched Program, `core.change_sets.program_coverage`.

A new Slot always opens at pick-your-weight. Whether it then calibrates for
the window or settles in its first Session depends on whether the exercise
already has a calibration start in the Program (`core.training.calibration`).
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from core.areas import get_area
from core.change_sets.impacts import Render
from core.change_sets.lines import LineKind
from core.change_sets.program_apply import is_swap
from core.habits import get_habit_or_raise
from core.training.calibration import CALIBRATION_DAYS, calibration_start
from core.training.equipment import is_available
from core.training.exercise_availability import is_unavailable
from core.training.exercises import get_exercise_or_raise
from core.training.programs import get_card_or_raise, get_program_or_raise, live_cards_for_program
from core.training.progression_rule import format_load
from core.training.slots import get_slot_or_raise, live_slots_for_card

Impact = Callable[[sqlite3.Connection, Any, date], Render]

OPENS = "opens at pick-your-weight"


def _exercise(conn: sqlite3.Connection, exercise_id: int) -> str:
    return get_exercise_or_raise(conn, exercise_id)["name"]


def warnings(conn: sqlite3.Connection, exercise_id: int) -> str:
    """A warning, never a refusal: the exercise may still be what you want."""
    row = get_exercise_or_raise(conn, exercise_id)
    text = ""
    if row["equipment"] is not None and not is_available(conn, row["equipment"]):
        text += f" ⚠️ needs {row['equipment']}, which you have not marked available."
    if is_unavailable(conn, exercise_id):
        text += f" ⚠️ you marked {row['name']} unavailable."
    return text


def _program_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, program_id: int | None) -> str:
        program = get_program_or_raise(copy, program_id)
        area = get_area(copy, program["area_id"])["label"]
        habit = program["habit_id"]
        runs = f' Run by Habit "{get_habit_or_raise(copy, habit)["name"]}".' if habit is not None else ""
        return f'New Program "{program["name"]}" in {area}.{runs}'
    return render


def _habit_name(conn: sqlite3.Connection, habit_id: int | None) -> str:
    return f'"{get_habit_or_raise(conn, habit_id)["name"]}"' if habit_id is not None else "none"


def _program_edit(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = get_program_or_raise(conn, p.program_id)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = get_program_or_raise(copy, p.program_id)
        parts = []
        if after["name"] != before["name"]:
            parts.append(f"name {before['name']} → {after['name']}")
        if after["habit_id"] != before["habit_id"]:
            parts.append(f"Habit {_habit_name(copy, before['habit_id'])} → {_habit_name(copy, after['habit_id'])}")
        if after["active"] != before["active"]:
            since = copy.execute(
                "SELECT effective_from FROM program_active_version WHERE program_id = ? "
                "ORDER BY effective_from DESC, id DESC LIMIT 1", (p.program_id,),
            ).fetchone()["effective_from"]
            words = {0: "no", 1: "yes"}
            parts.append(f"active {words[before['active']]} → {words[after['active']]} from {since}")
        if not parts:
            raise ValueError("this program_edit changes nothing")
        return f'Program "{before["name"]}": {"; ".join(parts)}.'
    return render


def _program_retire(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    name = get_program_or_raise(conn, p.program_id)["name"]
    return lambda copy, _: f'Retires Program "{name}"; past Sessions keep what they froze.'


def _card_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, card_id: int | None) -> str:
        card = get_card_or_raise(copy, card_id)
        return f'New Card "{card["name"]}" in "{get_program_or_raise(copy, card["program_id"])["name"]}".'
    return render


def _card_edit(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = get_card_or_raise(conn, p.card_id)["name"]
    return lambda copy, _: f'Card "{before}" → "{get_card_or_raise(copy, p.card_id)["name"]}".'


def _card_retire(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    name = get_card_or_raise(conn, p.card_id)["name"]
    count = len(live_slots_for_card(conn, p.card_id))
    return lambda copy, _: f'− Card "{name}" ({count} Slot{"" if count == 1 else "s"}).'


def _card_reorder(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, _: int | None) -> str:
        return f"Card order: {' → '.join(c['name'] for c in live_cards_for_program(copy, p.program_id))}."
    return render


def _slot_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, slot_id: int | None) -> str:
        slot = get_slot_or_raise(copy, slot_id)
        card = get_card_or_raise(copy, slot["card_id"])
        if calibration_start(copy, card["program_id"], slot["exercise_id"]) is None:
            opens = f"{OPENS}, calibrates {CALIBRATION_DAYS} days"
        else:
            opens = f"{OPENS}; its first Session settles the weight"
        return (
            f"{card['name']}: + {_exercise(copy, slot['exercise_id'])} "
            f"{slot['target_sets']} × {slot['rep_lo']}–{slot['rep_hi']} ({opens})."
            f"{warnings(copy, slot['exercise_id'])}"
        )
    return render


def _jump(increment: int | None) -> str:
    return format_load(increment) if increment is not None else "by equipment"


def _slot_changes(before: sqlite3.Row, after: sqlite3.Row, swap: bool) -> list[str]:
    parts = []
    if after["target_sets"] != before["target_sets"]:
        parts.append(f"{before['target_sets']} → {after['target_sets']} sets")
    if (after["rep_lo"], after["rep_hi"]) != (before["rep_lo"], before["rep_hi"]):
        parts.append(f"{before['rep_lo']}–{before['rep_hi']} → {after['rep_lo']}–{after['rep_hi']} reps")
    if after["increment"] != before["increment"] and not swap:
        parts.append(f"jump {_jump(before['increment'])} → {_jump(after['increment'])}")
    return parts


def _slot_edit(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = get_slot_or_raise(conn, p.slot_id)
    swap = is_swap(conn, p)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = get_slot_or_raise(copy, p.slot_id)
        parts = _slot_changes(before, after, swap)
        old = _exercise(copy, before["exercise_id"])
        if swap:
            new = after["exercise_id"]
            head = f"{old} → {_exercise(copy, new)} ({OPENS})"
            return f"{'; '.join([head, *parts])}.{warnings(copy, new)}"
        if not parts:
            raise ValueError("this slot_edit changes nothing")
        return f"{old}: {'; '.join(parts)}."
    return render


def _slot_retire(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    slot = get_slot_or_raise(conn, p.slot_id)
    card = get_card_or_raise(conn, slot["card_id"])["name"]
    name = _exercise(conn, slot["exercise_id"])
    return lambda copy, _: f"{card}: − {name}."


def _slot_reorder(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, _: int | None) -> str:
        names = [_exercise(copy, s["exercise_id"]) for s in live_slots_for_card(copy, p.card_id)]
        return f"{get_card_or_raise(copy, p.card_id)['name']} order: {' → '.join(names)}."
    return render


PROGRAM_IMPACTS: Mapping[LineKind, Impact] = {
    LineKind.PROGRAM_CREATE: _program_create,
    LineKind.PROGRAM_EDIT: _program_edit,
    LineKind.PROGRAM_RETIRE: _program_retire,
    LineKind.CARD_CREATE: _card_create,
    LineKind.CARD_EDIT: _card_edit,
    LineKind.CARD_RETIRE: _card_retire,
    LineKind.CARD_REORDER: _card_reorder,
    LineKind.SLOT_CREATE: _slot_create,
    LineKind.SLOT_EDIT: _slot_edit,
    LineKind.SLOT_RETIRE: _slot_retire,
    LineKind.SLOT_REORDER: _slot_reorder,
}
