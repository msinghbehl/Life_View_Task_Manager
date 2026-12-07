"""The Block Review -- ticket 113's whole LLM surface, and the ONLY LLM
write path the strength-training feature ever gets (LVTM-0033). Produces
exactly two things at a Block boundary and nothing else:

1. **Prose**, into `core.coaching_note` under a NEW `period_key`
   namespace (`fitness-<block_id>`, `core.training.block
   .period_key_for_block`) -- a fact (LVTM-0015), archived in Growth
   beside the existing monthly note, and NEVER pushed.
2. **A proposed whole-Program diff**
   (`core.training.block_review_diff.build_program_diff`) -- mechanical,
   fold-only, surfaced for the caller to show behind an explicit
   confirmation gate.

⚠️ **This module never writes a Slot, and never imports anything that
would let it.** The one write path onto a Slot lives in a sibling
module entirely, and is deliberately NOT imported here. Applying the
diff is a separate, explicitly-called step downstream of a human's own
confirmation; generating a review must never reach it, no matter what
the gate or the model returns.

⚠️ **The data gate runs on every call, before the model is ever
invoked** -- shipped LIVE, knowing it will refuse for weeks against the
real database (CLAUDE.md: "a coach that says that is trustworthy; one
that guesses is not").

⚠️ **One call per Block, never per read.** The model is invoked only
when `core.training.block.block_should_end` is true AND the gate
passes -- and that same call also closes the reviewed Block and opens
the next one, so asking again immediately re-reads a freshly-opened
Block that is not due yet, and the model is never called a second time
for work already done. Reading the stored note
(`core.coaching_note.latest_coaching_note_for`) calls nothing at all.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date

from core.allowance_buffer import resolve_buffer_as_of
from core.training.block_review_diff import build_program_diff
from core.training.block_review_gate import assess_data_gate, refusal_message
from core.coaching_note import store_coaching_note
from core.model_caller import ModelCaller
from core.training.cardio_gain import program_cardio_stalls
from core.training.progression import deload_candidate
from core.training.block import (
    block_should_end,
    close_block_and_open_next,
    current_block_for,
    period_key_for_block,
)


@dataclass(frozen=True)
class BlockReviewResult:
    """`status` is one of `"not_due"` (the cadence trigger has not
    fired), `"refused"` (the data gate is unmet -- see `shortfalls`/
    `message`) or `"generated"` (the model ran once, the note is
    stored, and `diff` is the mechanical Program diff for the UI to
    show behind its own confirmation gate -- NOT yet written)."""

    status: str
    block_id: int | None = None
    shortfalls: list[str] = field(default_factory=list)
    message: str | None = None
    note: str | None = None
    diff: list[dict] = field(default_factory=list)


def find_weight_goal_id(conn: sqlite3.Connection) -> int | None:
    """The live Goal measured in POUNDS -- ticket 113's "named weight
    Goal" (70's own `assess_data_gate` requires one), resolved by unit
    alone, mirroring `_find_calorie_allowance_id` just below: this is a
    single-user system, so a unit lookup is unambiguous and there is at
    most one to find. Public (unlike that sibling helper) because the
    HTTP surface (`api_routes/training_block_review.py`) and the nightly
    tick (`notifier_ops/nightly.py`) both need the SAME resolution rather
    than two copies that could silently drift apart. `None` if no such
    Goal exists yet, in which case a caller must not call
    `assess_data_gate`/`generate_block_review` at all -- there is nothing
    to measure a weight shortfall against."""
    row = conn.execute(
        "SELECT id FROM goal_live WHERE unit = 'POUNDS' ORDER BY id LIMIT 1"
    ).fetchone()
    return int(row["id"]) if row is not None else None


def _find_calorie_allowance_id(conn: sqlite3.Connection) -> int | None:
    """The live Allowance measured in CALORIES -- resolved by unit, the
    same assumption `core.food_allowances.AUTOMATIC_UNITS` already
    makes (CALORIES/GRAMS are resolved from the unit alone, never a
    link), so there is at most one to find. `None` if no such Allowance
    exists yet, in which case the prompt below states a zero buffer
    rather than inventing one."""
    row = conn.execute(
        "SELECT id FROM allowance_live WHERE unit = 'CALORIES' ORDER BY id LIMIT 1"
    ).fetchone()
    return int(row["id"]) if row is not None else None


def _average_daily_calories(conn: sqlite3.Connection, start: date, today: date) -> int:
    """Mean LOGGED calories/day over `[start, today]`, over days that
    actually have a live CALORIES Entry -- never divided by the whole
    window length, which would silently understate the average on a
    window with un-logged gaps."""
    row = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(DISTINCT occurred_on) AS days "
        "FROM entry_live WHERE unit = 'CALORIES' AND occurred_on >= ? AND occurred_on <= ?",
        (start.isoformat(), today.isoformat()),
    ).fetchone()
    days = int(row["days"])
    if days == 0:
        return 0
    return int(row["total"]) // days


def _build_prompt(
    conn: sqlite3.Connection,
    program_id: int,
    block_start: date,
    today: date,
    diff: list[dict],
) -> str:
    """Observation only, never a recommendation the model authors
    itself (ticket 113's tone boundary; LVTM-0033). ⚠️ States the
    logged-calories figure as a LOWER BOUND and names the buffer in
    force (ticket 69) -- the one required guard against the specific
    harmful-advice failure mode ticket 113 calls out: a model reasoning
    "you ate X and didn't lose weight, so cut food" when logged intake
    is already structurally under-counted."""
    calorie_allowance_id = _find_calorie_allowance_id(conn)
    avg_calories = _average_daily_calories(conn, block_start, today)
    buffer = (
        resolve_buffer_as_of(conn, calorie_allowance_id, today)
        if calorie_allowance_id is not None
        else 0
    )
    stalled = deload_candidate(conn, program_id)
    cardio_stalled = program_cardio_stalls(conn, program_id)
    cardio_line = (
        f"Cardio with no Gain in its last two Sessions (never a deload reason): "
        f"{', '.join(cardio_stalled)}. " if cardio_stalled else ""
    )
    progress_lines = (
        "; ".join(f"{entry['exercise_name']}: {entry['summary']}" for entry in diff)
        or "every lift is where the Program says"
    )

    return (
        "Write a short, specific block-review coaching note (a few sentences, must fit a "
        "single Telegram message). Observation only -- you may explain a number, but you "
        "must never set, override, recommend, or contradict one; every number the user "
        "acts on already comes from a fold, not from you. "
        f"Block window: {block_start.isoformat()} to {today.isoformat()}. "
        f"Average logged calories/day: {avg_calories} kcal. "
        f"⚠ This logged figure is a LOWER BOUND on actual intake, not the true total -- "
        f"it excludes a {buffer} kcal/day unlogged buffer currently in force for food that "
        "is never logged (cooking oil, sauce, condiments, cream). Never reason as if the "
        "logged number were complete, and never recommend eating less because of it -- "
        "actual intake is at least this high, usually higher. "
        f"Deload candidate (more than one Slot stalled this Block): {stalled}. "
        f"{cardio_line}"
        "Where each lift stands now against the Program's written values, already decided "
        "by a fold -- narrate "
        f"them, never re-decide or contradict them: {progress_lines}."
    )


def generate_block_review(
    conn: sqlite3.Connection,
    program_id: int,
    weight_goal_id: int,
    model: ModelCaller,
    today: date,
) -> BlockReviewResult:
    """The one entry point. Checks cadence, then the data gate, then --
    only if both pass -- calls `model` exactly once, stores the note,
    builds (but never applies) the Program diff, and closes the
    reviewed Block. Never touches `slot`, directly or indirectly, under
    any outcome."""
    if not block_should_end(conn, program_id, today):
        return BlockReviewResult(status="not_due")

    block = current_block_for(conn, program_id, today)
    gate = assess_data_gate(conn, program_id, weight_goal_id, today)
    if not gate["ok"]:
        shortfalls = list(gate["shortfalls"])
        return BlockReviewResult(
            status="refused", shortfalls=shortfalls, message=refusal_message(shortfalls)
        )

    block_start = date.fromisoformat(str(block["started_on"]))
    diff = build_program_diff(conn, program_id)
    prompt = _build_prompt(conn, program_id, block_start, today, diff)
    body = model(prompt).strip()

    closed_block_id, _new_block_id = close_block_and_open_next(conn, program_id, today)
    store_coaching_note(conn, period_key_for_block(closed_block_id), body)

    return BlockReviewResult(status="generated", block_id=closed_block_id, note=body, diff=diff)
