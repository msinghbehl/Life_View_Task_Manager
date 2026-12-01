"""The text of a Reading's receipt (ticket 25; LVTM-0041 for a `level` Goal).

```
sum    📈 <Goal>: 25 min (25% to target)
level  📈 <Goal>: 209.2 lb logged · week so far 208.6 (3) · last week 209.9 (31% to target)
```

A `level` Goal's percentage is its headline's: the last completed week's
average, never the Reading just logged.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.goal_readings import current_value, progress
from core.goal_weekly import week_so_far, weekly_reading
from core.goals import MeasureKind
from core.units import Unit


def percent(fraction: Fraction) -> int:
    """Exact integer percentage, floored -- never a float (LVTM-0007's
    rule extended to every derived quantity a receipt displays)."""
    scaled = fraction * 100
    return scaled.numerator // scaled.denominator


def reading_receipt_text(
    conn: sqlite3.Connection, goal: sqlite3.Row, logged: int, today: date
) -> str:
    unit = Unit(goal["unit"])
    goal_id = int(goal["id"])
    pct = percent(progress(conn, goal_id, today=today))
    if MeasureKind(goal["measure_kind"]) is MeasureKind.SUM:
        return f"📈 {goal['name']}: {unit.format(current_value(conn, goal_id, today=today))} {unit.value} ({pct}% to target)"
    parts = [f"📈 {goal['name']}: {unit.format(logged)} {unit.value} logged"]
    so_far = week_so_far(conn, goal_id, on=today)
    if so_far is not None:
        parts.append(f"week so far {unit.format(so_far.value)} ({so_far.count})")
    headline = weekly_reading(conn, goal_id, on=today)
    if headline.source == "completed_week":
        parts.append(f"last week {unit.format(headline.value)} ({pct}% to target)")
        return " · ".join(parts)
    return " · ".join(parts) + f" ({pct}% to target)"
