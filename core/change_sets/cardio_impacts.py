"""The impact each cardio line shows (ticket 179 D3), read before and after on
the dry run's copy. A Slot line names its Card, as 172's do. The range shown
for a live Slot is the one its next Session opens at
(`next_cardio_prescription`), never the stored seed, except where an edit
re-seeds: then it says the range resets to the seed. The Program's cardio
minutes are not here but in `core.change_sets.program_coverage`.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from core.change_sets.impacts import Render
from core.change_sets.lines import LineKind
from core.change_sets.program_impacts import warnings
from core.training.cardio_progression import DEFAULT_INCREMENT, next_cardio_prescription
from core.training.cardio_slots import RESEEDS, get_live_cardio_slot_or_raise, live_cardio_slots_for_card
from core.training.exercises import get_exercise_or_raise
from core.training.programs import get_card_or_raise

Impact = Callable[[sqlite3.Connection, Any, date], Render]


def minutes(lo: int, hi: int) -> str:
    return f"{lo} min" if lo == hi else f"{lo}–{hi} min"


def _name(conn: sqlite3.Connection, exercise_id: int) -> str:
    return get_exercise_or_raise(conn, exercise_id)["name"]


def _card(conn: sqlite3.Connection, slot: sqlite3.Row) -> str:
    return get_card_or_raise(conn, slot["card_id"])["name"]


def _opens_at(conn: sqlite3.Connection, slot: sqlite3.Row) -> str:
    opens = next_cardio_prescription(conn, slot)
    return minutes(opens["min_lo"], opens["min_hi"])


def _step(increment: int | None) -> str:
    if increment == 0:
        return "none (an interval)"
    return f"{DEFAULT_INCREMENT if increment is None else increment} min"


def _grows(increment: int | None) -> str:
    return "an interval that never grows" if increment == 0 else f"steps {_step(increment)}"


def _exercise_add(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, exercise_id: int | None) -> str:
        row = get_exercise_or_raise(copy, exercise_id)
        return f'New cardio Exercise "{row["name"]}" ({row["equipment"] or "no equipment"}).{warnings(copy, exercise_id)}'
    return render


def _slot_create(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    def render(copy: sqlite3.Connection, slot_id: int | None) -> str:
        slot = get_live_cardio_slot_or_raise(copy, slot_id)
        return (
            f"{_card(copy, slot)}: + {_name(copy, slot['exercise_id'])} {minutes(slot['min_lo'], slot['min_hi'])}, "
            f"Zone {slot['zone']}, {_grows(slot['increment'])} (the seed: your Bouts move it from here)."
            f"{warnings(copy, slot['exercise_id'])}"
        )
    return render


def _changes(copy: sqlite3.Connection, before: sqlite3.Row, after: sqlite3.Row) -> list[str]:
    parts = []
    if after["exercise_id"] != before["exercise_id"]:
        parts.append(f"{_name(copy, before['exercise_id'])} → {_name(copy, after['exercise_id'])}")
    if after["zone"] != before["zone"]:
        parts.append(f"Zone {before['zone']} → {after['zone']}")
    if after["increment"] != before["increment"]:
        parts.append(f"step {_step(before['increment'])} → {_step(after['increment'])}")
    if after["notes"] != before["notes"]:
        parts.append(f"notes {before['notes'] or 'none'} → {after['notes'] or 'none'}")
    return parts


def _slot_edit(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = get_live_cardio_slot_or_raise(conn, p.cardio_slot_id)
    was = _opens_at(conn, before)

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        after = get_live_cardio_slot_or_raise(copy, p.cardio_slot_id)
        parts = _changes(copy, before, after)
        now = _opens_at(copy, after)
        if any(after[key] != before[key] for key in RESEEDS):
            parts.append(f"the range resets to the stated seed {now}" + (f" (from {was})" if was != now else ""))
        elif now != was:
            parts.append(f"next opens at {now} (was {was})")
        swapped = after["exercise_id"] != before["exercise_id"]
        head = f"{_card(copy, after)}: " + ("" if swapped else f"{_name(copy, after['exercise_id'])}: ")
        return f"{head}{'; '.join(parts)}.{warnings(copy, after['exercise_id']) if swapped else ''}"
    return render


def _slot_retire(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    slot = get_live_cardio_slot_or_raise(conn, p.cardio_slot_id)
    text = f"{_card(conn, slot)}: − {_name(conn, slot['exercise_id'])} {_opens_at(conn, slot)}, Zone {slot['zone']}."
    return lambda copy, _: text


def _order(conn: sqlite3.Connection, card_id: int) -> list[str]:
    return [_name(conn, slot["exercise_id"]) for slot in live_cardio_slots_for_card(conn, card_id)]


def _slot_reorder(conn: sqlite3.Connection, p: Any, today: date) -> Render:
    before = [slot["id"] for slot in live_cardio_slots_for_card(conn, p.card_id)]

    def render(copy: sqlite3.Connection, _: int | None) -> str:
        if [slot["id"] for slot in live_cardio_slots_for_card(copy, p.card_id)] == before:
            raise ValueError("this cardio_slot_reorder changes nothing")
        return f"{get_card_or_raise(copy, p.card_id)['name']} cardio order: {' → '.join(_order(copy, p.card_id))}."
    return render


CARDIO_IMPACTS: Mapping[LineKind, Impact] = {
    LineKind.CARDIO_EXERCISE_ADD: _exercise_add,
    LineKind.CARDIO_SLOT_CREATE: _slot_create,
    LineKind.CARDIO_SLOT_EDIT: _slot_edit,
    LineKind.CARDIO_SLOT_RETIRE: _slot_retire,
    LineKind.CARDIO_SLOT_REORDER: _slot_reorder,
}
