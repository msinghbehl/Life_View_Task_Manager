"""Backfill candidates -- Stake's `repair` tier (LVTM-0023; 14 D1/D4).

⚠️ **Deliberate scoping decision, flagged per this phase's own brief.**
14 D1 names two shapes: an unlogged/broken Habit or Floor Allowance
period (mechanically detectable -- a real `FAILED` verdict sits in the
domain log already) and an unlogged **Cap** period, which closes `met`
("zero consumed is trivially under bound") and so *hides* the fact that
nothing was logged at all -- the system has no Entry to be suspicious
of, and nothing to query. This module detects **only the first shape**:
a Habit or Allowance (of either direction) whose most-recently-closed
period is `FAILED` (not shielded, not paused) via
`notifier_ops.period_close.all_last_closes`. A Floor Allowance that
genuinely failed from zero logged Entries falls out of this naturally
(it closes `FAILED`, exactly like an unlogged Habit); a Cap Allowance's
"revoked fake win" is structurally excluded, because it never produces a
`FAILED` outcome to detect -- there is nothing to special-case. No
attempt is made to infer "you probably forgot to log something" for a
Cap; the ticket that requested this phase names that inference as
information the system cannot have.

Magnitude and dedupe key both come from `notifier_ops.period_close`,
never recomputed here.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.period_outcomes import FoldedOutcome
from notifier_ops.period_close import all_closes
from notifier_ops.stake import Candidate, Tier

BACKFILL_HABIT_KIND = "backfill_habit"
BACKFILL_ALLOWANCE_KIND = "backfill_allowance"


def backfill_candidates(conn: sqlite3.Connection, today: date) -> list[Candidate]:
    """Every live Habit/Allowance's every closed period that FAILED
    (unshielded) -- one `Candidate` per FAILED period, tier `REPAIR`,
    magnitude-ranked by the streak-break loss that period booked.

    ⚠️ Review fix: walks `notifier_ops.period_close.all_closes` (the
    FULL closed-period history), not just each entity's most-recent
    close -- a Habit that fails two periods in a row before the notifier
    next runs (e.g. a missed Check-in window) must still surface BOTH
    breaks as separate, independently-dedupeable candidates, not lose
    the older one the instant it stops being the tail. Includes
    candidates already asked about (dedupe filtering is the caller's job
    -- `notifier_ops.checkin` -- so this list can also answer "which
    entities broke last night" for fact-line purposes, via
    `notifier_ops.period_close.all_last_closes`, which stays tail-only
    since a fact line is one line, not a history lecture)."""
    candidates: list[Candidate] = []
    for close in all_closes(conn, today):
        if close.outcome is not FoldedOutcome.FAILED:
            continue

        if close.entity_table == "habit":
            dedupe_kind = BACKFILL_HABIT_KIND
            question = (
                f'Did you actually do "{close.name}" on {close.period_end.isoformat()}? '
                "Answering restores the streak."
            )
        else:
            dedupe_kind = BACKFILL_ALLOWANCE_KIND
            question = (
                f'Was there really nothing logged against "{close.name}" for the period '
                f"ending {close.period_end.isoformat()}? Answering can revoke a fake win "
                "or confirm it."
            )

        candidates.append(
            Candidate(
                kind=dedupe_kind,
                tier=Tier.REPAIR,
                entity_table=close.entity_table,
                entity_id=close.entity_id,
                entity_name=close.name,
                question_text=question,
                secondary_sort=(close.break_magnitude,),
                dedupe_kind=dedupe_kind,
                dedupe_entity_id=close.entity_id,
                dedupe_period_start=close.period_start.isoformat(),
            )
        )
    return candidates
