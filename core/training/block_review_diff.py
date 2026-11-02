"""The mechanical whole-Program diff ticket 113's review proposes --
never the LLM's job (LVTM-0033: "the coach sets no numbers"). Every
entry here is `core.training.progression.progress_for_slot`'s own fold, read
fresh for every live Slot across every live Card of a Program; nothing
in this module invents a number, and nothing here calls an LLM.

`build_program_diff` is a plain read. `apply_program_diff` is the ONE
write path in the entire feature that reaches `core.training.slots.edit_slot` --
called only downstream of the user's explicit confirmation tap, per
LVTM-0009/LVTM-0029's *shape*, not their exemption: a Program fails
0029's "whole config in one sentence" test outright, so the write lands
in a form, on one screen, applied only on an explicit confirmation,
never a chat turn and never a partial trickle mid-Block.

⚠️ **`core.training.block_review` (the generation module) never imports this
module's `apply_program_diff`, and never calls `core.training.slots.edit_slot`
itself** -- see that module's own docstring and
`tests/test_block_review.py::TestNeverWritesASlotDirectly` for the
grep-based proof. This is what keeps "the review never writes a Slot
directly" true by construction rather than by convention alone.
"""
from __future__ import annotations

import sqlite3

from core.training.exercises import get_exercise_or_raise
from core.training.programs import get_live_program_or_raise, live_cards_for_program
from core.training.progression import progress_for_slot
from core.training.slots import edit_slot, live_slots_for_card


def build_program_diff(conn: sqlite3.Connection, program_id: int) -> list[dict]:
    """One entry per live Slot whose fold proposes an actual change.
    `status == "progress"` carries a real load/rep change
    (`applicable: True`); `status == "needs_increment"` is surfaced too
    (`applicable: False`, `next.load: None`) so a reviewer can see
    "earned a jump, but the increment isn't set" without this module
    guessing a number on its behalf. A `"hold"` Slot produces no entry
    at all -- there is nothing to diff."""
    get_live_program_or_raise(conn, program_id)
    entries: list[dict] = []
    for card in live_cards_for_program(conn, program_id):
        for slot in live_slots_for_card(conn, card["id"]):
            result = progress_for_slot(conn, slot["id"])
            if result["status"] == "hold":
                continue
            exercise = get_exercise_or_raise(conn, slot["exercise_id"])
            entries.append(
                {
                    "slot_id": slot["id"],
                    "card_id": card["id"],
                    "card_name": card["name"],
                    "exercise_id": slot["exercise_id"],
                    "exercise_name": exercise["name"],
                    "status": result["status"],
                    "applicable": result["status"] == "progress",
                    "current": {
                        "load": slot["load"],
                        "rep_lo": slot["rep_lo"],
                        "rep_hi": slot["rep_hi"],
                    },
                    "next": {
                        "load": result["next_load"],
                        "rep_lo": result["next_rep_lo"],
                        "rep_hi": result["next_rep_hi"],
                    },
                    "summary": result["summary"],
                }
            )
    return entries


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
        )
        written += 1
    return written
