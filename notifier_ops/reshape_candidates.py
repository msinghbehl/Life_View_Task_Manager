"""Re-shape candidates for the Check-in (ticket 170; CONTEXT.md "Re-shape").

A Re-shape is a `prevent`-tier question: what served a Goal may be about to
go stale. `secondary_sort` leads with -1, below any Review's
`missed_reviews` (0 or 1), so it ranks after every Review in the tier. It
is never a push of its own (LVTM-0015) and carries no draft.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.reshapes import open_reshapes
from notifier_ops.stake import Candidate, Tier

RESHAPE_KIND = "reshape"


def reshape_candidates(conn: sqlite3.Connection, today: date) -> list[Candidate]:
    return [
        Candidate(
            kind=RESHAPE_KIND,
            tier=Tier.PREVENT,
            entity_table="goal",
            entity_id=reshape.goal_id,
            entity_name=reshape.goal_name,
            question_text=reshape.question,
            secondary_sort=(-1, reshape.event_date.toordinal()),
            dedupe_kind=RESHAPE_KIND,
            dedupe_entity_id=reshape.goal_id,
            dedupe_period_start=reshape.event_date.isoformat(),
        )
        for reshape in open_reshapes(conn, today)
    ]
