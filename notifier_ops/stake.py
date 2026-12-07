"""Stake: a tier, not a magnitude (LVTM-0023; ticket 14). Ranks the
Check-in's/Last Call's candidate questions by what the answer *does* --
**repair > prevent > exit** -- with a magnitude breaking ties only
*inside* a tier, never across one.

⚠️ **Never reads forgone XP anywhere in this file** -- grep-checkable,
and asserted by `tests/test_notifier_stake.py`. LVTM-0023 names three
separate reasons forgone XP mis-prices every one of the three candidate
types; this module must never import `core.economy.fold.forgone` or any
name containing "forgone".
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum


class Tier(Enum):
    """`repair < prevent < exit` -- the sort order IS the enum's own
    value order, so `rank_candidates` needs no separate lookup table."""

    REPAIR = 1
    PREVENT = 2
    EXIT = 3


@dataclass(frozen=True)
class Candidate:
    """One Check-in/Last Call question, fully self-describing so
    `rank_candidates` never has to reach back into the domain to compare
    two of them.

    `secondary_sort` breaks ties **within a tier only** -- larger sorts
    first. For `repair` it is `(magnitude,)` (LVTM-0014's streak-break
    loss); for `prevent` (Review) it is `(missed_reviews, -due_ordinal)`;
    for `exit` (Overdue Goal) it is `(slips_exhausted, days_overdue)`,
    reusing 12 D6's own `slips_exhausted DESC, days_overdue DESC`
    verbatim. Never compared *across* tiers -- `rank_candidates` sorts by
    `tier` first, always.

    `dedupe_kind`/`dedupe_entity_id`/`dedupe_period_start` are the exact
    `notifications_sent` key 14 D7 assigns this candidate type.
    """

    kind: str  # "backfill_habit" | "backfill_allowance" | "review" | "reshape" | "overdue_goal"
    tier: Tier
    entity_table: str  # "habit" | "allowance" | "goal"
    entity_id: int
    entity_name: str
    question_text: str
    secondary_sort: tuple[int, ...]
    dedupe_kind: str
    dedupe_entity_id: int
    dedupe_period_start: str  # ISO date


def rank_candidates(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Sort by tier first (repair, then prevent, then exit), and only
    within a tier by `secondary_sort`, largest first. A stable sort, so
    candidates that are fully tied keep their input order -- "the
    ordering is stable by construction" (14's own closing note)."""
    return sorted(
        candidates,
        key=lambda c: (c.tier.value, tuple(-v for v in c.secondary_sort)),
    )
