"""The verdict an Overdue dated Goal's Check-in states (ticket 163 D1).

Nothing here decides anything: it reads the figure the data gives
(`core.goal_weekly.verdict_reading` for a `level` Goal, LVTM-0041; the
running total for a `sum` Goal) and compares it with the target. The user
answers; nothing auto-closes (LVTM-0011). Pure, writes nothing.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

from core.goal_readings import current_value
from core.goal_weekly import verdict_reading
from core.goals import MeasureKind
from core.units import Unit

_SUFFIX = {Unit.POUNDS: " lb", Unit.CALORIES: " cal", Unit.MINUTES: " min", Unit.GRAMS: " g", Unit.FLUID_OUNCES: " oz"}


@dataclass(frozen=True)
class Verdict:
    week_start: date | None  # None for a `sum` Goal's total
    unit: Unit
    value: int
    target: int
    met: bool

    @property
    def gap(self) -> str:
        return self.unit.format(abs(self.value - self.target))

    def brief(self) -> str:
        """`Week of Nov 30 avg 205.3 vs target 200.0` -- the confirm
        prompt's figure, with no unit word or verdict wording."""
        head = f"Week of {day_label(self.week_start)} avg" if self.week_start else "Total"
        return f"{head} {self.unit.format(self.value)} vs target {self.unit.format(self.target)}"


def day_label(day: date) -> str:
    return f"{day:%b} {day.day}"


def _amount(unit: Unit, amount: int) -> str:
    return unit.format(amount) + _SUFFIX.get(unit, "")


def verdict_for(conn: sqlite3.Connection, goal: sqlite3.Row, today: date) -> Verdict | None:
    """`None` for an unmeasured Goal, or a `level` Goal with no completed
    week that has a Reading by its due date."""
    if goal["measure_kind"] is None:
        return None
    unit = Unit(goal["unit"])
    start, target = int(goal["start_value"]), int(goal["target_value"])
    if MeasureKind(goal["measure_kind"]) is MeasureKind.LEVEL:
        reading = verdict_reading(conn, int(goal["id"]), date.fromisoformat(goal["target_date"]), today=today)
        if reading is None:
            return None
        week_start, value = reading.week_start, reading.value
    else:
        week_start, value = None, current_value(conn, int(goal["id"]), today=today)
    met = value <= target if target < start else value >= target
    return Verdict(week_start, unit, value, target, met)


def verdict_sentence(v: Verdict) -> str:
    label = f"Week of {day_label(v.week_start)}: avg" if v.week_start else "Total"
    return (
        f"{label} {_amount(v.unit, v.value)} vs target {_amount(v.unit, v.target)} "
        f"— {'met' if v.met else 'short'} by {v.gap}."
    )
