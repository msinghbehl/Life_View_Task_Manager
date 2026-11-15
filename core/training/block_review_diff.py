"""The mechanical whole-Program diff ticket 113's review proposes --
never the LLM's job (LVTM-0033: "the coach sets no numbers"). Every
entry here is a fold, read fresh for every live Slot across every live
Card of a Program; nothing in this module invents a number, and nothing
here calls an LLM.

Ticket 129 (D6): a Slot's load moves on its own now. The diff proposes
where you ARE -- `core.training.prescription.next_prescription(slot)` --
against the Slot's stored template `(load, rep_lo, rep_hi)`, not the raw
progression verdict. A Session frozen at 145 lb whose Slot still says 135 lb
is a diff entry even when the most recent Session held: the template is
what the next Session is NOT opening at, and the review is where you
save that back.

`build_program_diff` is a plain read. `apply_program_diff` is the ONE
write path in the entire feature that reaches `core.training.slots.edit_slot` --
called only downstream of the user's explicit confirmation tap, per
LVTM-0009/LVTM-0029's *shape*, not their exemption: a Program fails
0029's "whole config in one sentence" test outright, so the write lands
in a form, on one screen, applied only on an explicit confirmation,
never a chat turn and never a partial trickle mid-Block. Applying an
entry re-seeds the Slot (`edit_slot`, D1), so the next Session opens at
the same prescription the entry showed.

⚠️ **`core.training.block_review` (the generation module) never imports this
module's `apply_program_diff`, and never calls `core.training.slots.edit_slot`
itself** -- see that module's own docstring and
`tests/test_block_review.py::TestNeverWritesASlotDirectly` for the
grep-based proof. This is what keeps "the review never writes a Slot
directly" true by construction rather than by convention alone.
"""
from __future__ import annotations

import sqlite3

from core.training.exercises import get_exercise_or_raise, is_timed
from core.training.prescription import next_prescription
from core.training.programs import get_live_program_or_raise, live_cards_for_program
from core.training.progression import progress_for_slot
from core.training.progression_rule import format_load
from core.training.slots import edit_slot, live_slots_for_card


def _entry(
    card: sqlite3.Row,
    slot: sqlite3.Row,
    exercise: sqlite3.Row,
    *,
    status: str,
    next_values: dict,
    summary: str,
) -> dict:
    return {
        "slot_id": slot["id"],
        "card_id": card["id"],
        "card_name": card["name"],
        "exercise_id": slot["exercise_id"],
        "exercise_name": exercise["name"],
        "timed": is_timed(exercise),
        "status": status,
        "applicable": status == "progress",
        "current": {"load": slot["load"], "rep_lo": slot["rep_lo"], "rep_hi": slot["rep_hi"]},
        "next": {
            "load": next_values["load"],
            "rep_lo": next_values["rep_lo"],
            "rep_hi": next_values["rep_hi"],
        },
        "summary": summary,
    }


def _diff_entry(conn: sqlite3.Connection, card: sqlite3.Row, slot: sqlite3.Row) -> dict | None:
    """One Slot's entry, or `None` when there is nothing to save back. A
    `needs_increment` fold is surfaced as-is (never applied). Otherwise the
    entry is where the next Session opens, when that differs from the
    stored template."""
    exercise = get_exercise_or_raise(conn, slot["exercise_id"])
    result = progress_for_slot(conn, slot["id"])
    # `calibrating` takes the path below on purpose: the weight it settled is
    # where the next Session opens, so saving it back is an applicable change.
    if result["status"] == "needs_increment":
        next_values = {"load": None, "rep_lo": slot["rep_lo"], "rep_hi": slot["rep_hi"]}
        return _entry(
            card, slot, exercise, status="needs_increment",
            next_values=next_values, summary=result["summary"],
        )
    opens_at = next_prescription(conn, slot)
    template = (slot["load"], slot["rep_lo"], slot["rep_hi"])
    if (opens_at["load"], opens_at["rep_lo"], opens_at["rep_hi"]) == template:
        return None
    unit = " s" if is_timed(exercise) else ""  # a hold's range is seconds (ticket 155)
    summary = (
        f"now {format_load(opens_at['load'])} × {opens_at['rep_lo']}–{opens_at['rep_hi']}{unit} "
        f"(Program: {format_load(slot['load'])} × {slot['rep_lo']}–{slot['rep_hi']}{unit})"
    )
    return _entry(
        card, slot, exercise, status="progress",
        next_values=opens_at, summary=summary,
    )


def build_program_diff(conn: sqlite3.Connection, program_id: int) -> list[dict]:
    """One entry per live Slot whose stored template differs from where its
    next Session opens (`status == "progress"`, `applicable: True`), plus one
    per Slot whose fold reports `needs_increment` (`applicable: False`,
    `next.load: None`) so a reviewer sees "earned a jump, but the increment
    isn't set" without this module guessing a number. A Slot already at its
    template produces no entry at all."""
    get_live_program_or_raise(conn, program_id)
    entries: list[dict] = []
    for card in live_cards_for_program(conn, program_id):
        for slot in live_slots_for_card(conn, card["id"]):
            entry = _diff_entry(conn, card, slot)
            if entry is not None:
                entries.append(entry)
    return entries


# Ticket 129 (D9): the seed floor an applied entry re-seeds past. The id just
# before the oldest still-open Session, so a Session that is open right now and
# has not finished keeps its result; with no open Session, the newest Session.
_SEED_FLOOR_SQL = (
    "SELECT COALESCE((SELECT MIN(id) - 1 FROM session "
    "WHERE finished_at IS NULL AND deleted_at IS NULL), "
    "(SELECT COALESCE(MAX(id), 0) FROM session))"
)


def apply_program_diff(conn: sqlite3.Connection, diff_entries: list[dict]) -> int:
    """Writes every APPLICABLE entry (`status == "progress"`) via
    `core.training.slots.edit_slot`. Nothing is written until this is called,
    and every applicable entry handed to it is written in one pass --
    there is no partial-apply inside this function. A caller that wants
    the person's own per-slot opt-out filters `diff_entries` down to
    the kept rows BEFORE calling this, mirroring `core.sweep_apply`'s
    own opt-in-per-item shape. Returns the count of Slots actually
    written."""
    written = 0
    seed_floor = int(conn.execute(_SEED_FLOOR_SQL).fetchone()[0])
    for entry in diff_entries:
        if not entry.get("applicable"):
            continue
        next_values = entry["next"]
        edit_slot(
            conn,
            int(entry["slot_id"]),
            load=int(next_values["load"]),
            rep_lo=int(next_values["rep_lo"]),
            rep_hi=int(next_values["rep_hi"]),
            seed_floor=seed_floor,
        )
        written += 1
    return written
