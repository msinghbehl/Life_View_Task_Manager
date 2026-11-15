"""Plan: an Open-ended Goal becomes a Dated weight Goal split into monthly
Checkpoints, in one transaction (ticket 147b D3).

```
convert     open-ended -> dated, POUNDS, level, start_value -> target_value
reading     start_value on today, source web (the plan's first weigh-in)
checkpoints one weight + one strength per month end, today's month through
            target_date, the last on target_date; weight targets as sent
```

The weight targets come from the client (D5 proposes an even split, every
month editable); the server checks their count against the month ends, that
they move toward the target, and that the last one is the target.

⚠️ Any refusal rolls everything back: a bad month count must leave the Goal
open-ended with no Reading. Every step writes without committing, and the
one commit is at the end.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.goal_checkpoints import (
    insert_checkpoint_without_commit,
    month_ends,
    validate_weight_targets,
)
from core.goal_readings import add_reading_without_commit
from core.goals import MeasureKind
from core.goals_convert import convert_without_commit
from core.sources import Source
from core.units import Unit


def plan_goal(
    conn: sqlite3.Connection,
    goal_id: int,
    *,
    today: date,
    target_date: date,
    start_value: int,
    target_value: int,
    weight_targets: list[int],
) -> None:
    try:
        convert_without_commit(
            conn, goal_id, target_date=target_date, today=today, unit=Unit.POUNDS,
            measure_kind=MeasureKind.LEVEL, start_value=start_value, target_value=target_value,
        )
        add_reading_without_commit(conn, goal_id, start_value, today, today, source=Source.WEB)
        ends = month_ends(today, target_date)
        if len(weight_targets) != len(ends):
            raise ValueError(
                f"expected {len(ends)} weight targets, one per month end through "
                f"{target_date.isoformat()}, got {len(weight_targets)}"
            )
        validate_weight_targets(start_value, target_value, weight_targets)
        for due_on, weight in zip(ends, weight_targets, strict=True):
            insert_checkpoint_without_commit(conn, goal_id, "weight", due_on, weight)
            insert_checkpoint_without_commit(conn, goal_id, "strength", due_on, None)
    except Exception:
        conn.rollback()
        raise
    conn.commit()
