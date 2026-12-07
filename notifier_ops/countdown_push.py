"""`build_countdown` -- the 06:00 push (ticket 147d; CONTEXT.md "Countdown";
LVTM-0037). It says exactly what Today's block says: `core.countdown`'s state
and level, worded. No new fold lives here.

```
🟠 15 DAYS LEFT · at risk
<Goal name> · November checkpoint, Nov 30

Weight 208.9 (week avg) → 204.1 lb · 1.2 lb behind the line
Gym 2 of 3 this week · 1 left, 2 days to do it
Gains due: Chin-Up by Nov 26 (bodyweight × 5) · Leg Press by Nov 26 (220 × 14)
Eating yesterday: Calories ✓ 1,980 of 2,200 cal · Protein 🔴 short, 120 of 150 g
```

One bubble, plain text, it buzzes, no keyboard: it asks nothing. A line is
left out when its data is absent. 🔴 on the first line is only `missed`
(LVTM-0036); eating has its own verdict per Allowance and never moves it.

⚠️ The state names Habits and Allowances by id alone and carries no yesterday
total, so this reads the name, and that total as `bound - remaining - buffer`
at yesterday, through the public Allowance folds.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowance_log import current_bound, current_buffer, remaining
from core.countdown import countdown_level, countdown_state
from core.units import Unit
from notifier_ops.messages import CountdownPush, PushKind

_EMOJI = {"on_pace": "🟢", "at_risk": "🟠", "missed": "🔴"}
_WORD = {"on_pace": "on pace", "at_risk": "at risk", "missed": "missed"}
_SUFFIX = {Unit.POUNDS: " lb", Unit.CALORIES: " cal", Unit.MINUTES: " min", Unit.GRAMS: " g", Unit.FLUID_OUNCES: " oz"}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _amount(amount: int, unit: str, *, suffix: bool = True) -> str:
    """`Unit.format` with the whole part grouped by thousands and the unit
    said as the Web does: `$` in front, a short word behind."""
    kind = Unit(unit)
    text = kind.format(amount)
    sign = "-" if text.startswith("-") else ""
    whole, dot, frac = text.removeprefix("-").partition(".")
    body = f"{sign}{'$' if kind is Unit.USD else ''}{int(whole):,}{dot}{frac}"
    return body + (_SUFFIX.get(kind, "") if suffix else "")


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def gain_text(kind: str, pair: tuple[int, int]) -> str:
    """One next-Gain pair as the lift reads it: seconds, reps, or load × reps."""
    load, reps = pair
    if kind == "timed":
        return f"{reps} s"
    if load == 0:
        return f"bodyweight × {reps}"
    return f"{Unit.POUNDS.format(load).removesuffix('.0')} × {reps}"


def _first_lines(state: dict, level: str) -> list[str]:
    n = state["days_left"]
    days = "DUE TODAY" if n == 0 else f"{n} DAY{'' if n == 1 else 'S'} LEFT"
    checkpoint = state["checkpoint"]
    due = (
        f"{_MONTHS[int(checkpoint['due_on'][5:7]) - 1]} checkpoint, {_day(checkpoint['due_on'])}"
        if checkpoint else f"target {_day(state['goal']['target_date'])}"
    )
    return [f"{_EMOJI[level]} {days} · {_WORD[level]}", f"{state['goal']['name']} · {due}"]


def _weight_line(weight: dict) -> str:
    unit, behind = weight["unit"], weight["behind_by"]
    if behind == 0:
        pace = "on the line"
    else:
        pace = f"{_amount(abs(behind), unit)} {'behind' if behind > 0 else 'ahead of'} the line"
    label = {"completed_week": " (week avg)", "week_so_far": " (week so far)"}.get(weight["current_source"], "")
    return (
        f"Weight {_amount(weight['current_value'], unit, suffix=False)}{label} → "
        f"{_amount(weight['target_value'], unit)} · {pace}"
    )


def _week_line(week: dict, name: str) -> str | None:
    if week["required"] == 0:
        return None
    if week["paused"]:
        return f"{name} paused"
    if week["cadence"] == "day":
        return f"{name} {'done' if week['done'] >= week['required'] else 'not yet'} today"
    head = f"{name} {week['done']} of {week['required']} this week"
    if week["slack"] < 0:
        return f"{head} · can no longer be met"
    left, days = week["required"] - week["done"], week["days_left"]
    if left <= 0:
        return f"{head} · done"
    return f"{head} · {left} left, {days} {'day' if days == 1 else 'days'} to do it"


def _lift_text(lift: dict, today: date) -> str:
    if lift["missed"]:
        when = "missed"
    elif lift["due_on"] == today.isoformat():
        when = "due today"
    else:
        when = f"by {_day(lift['due_on'])}"
    gains = " or ".join(gain_text(lift["kind"], tuple(pair)) for pair in lift["next_gain"][:2])
    return f"{lift['name']} {when}" + (f" ({gains})" if gains else "")


def _yesterday_total(conn: sqlite3.Connection, allowance_id: int, day: date) -> int:
    return current_bound(conn, allowance_id, day) - remaining(conn, allowance_id, day) - current_buffer(conn, allowance_id, day)


def _eating_part(conn: sqlite3.Connection, eating: dict, name: str, today: date) -> str | None:
    verdict = eating["yesterday"]
    if verdict is None:
        return None
    if verdict == "paused":
        return f"{name} rest day"
    day, unit = today - timedelta(days=1), eating["unit"]
    figures = (
        f"{_amount(_yesterday_total(conn, eating['allowance_id'], day), unit, suffix=False)} of "
        f"{_amount(current_bound(conn, eating['allowance_id'], day), unit)}"
    )
    if verdict == "met":
        return f"{name} ✓ {figures}"
    return f"{name} 🔴 {'over' if verdict == 'breach' else 'short'}, {figures}"


def _names(conn: sqlite3.Connection, table: str, ids: list[int]) -> dict[int, str]:
    return {r["id"]: r["name"] for r in conn.execute(f"SELECT id, name FROM {table}_live") if r["id"] in ids}


def build_countdown(conn: sqlite3.Connection, today: date) -> CountdownPush | None:
    """`None` when no Goal is switched on to count down today."""
    state = countdown_state(conn, today)
    if state is None:
        return None
    level = countdown_level(state)
    habit_names = _names(conn, "habit", state["habit_ids"])
    allowance_names = _names(conn, "allowance", state["allowance_ids"])
    lines = _first_lines(state, level)
    body = [_weight_line(state["weight"]) if state["weight"] else None]
    body += [_week_line(week, habit_names[week["habit_id"]]) for week in state["habits"]]
    gains = state["gains_due"]
    body.append(
        "Gains due: " + " · ".join(_lift_text(lift, today) for lift in gains["lifts"])
        if gains and gains["lifts"] else None
    )
    parts = [_eating_part(conn, e, allowance_names[e["allowance_id"]], today) for e in state["eating"]]
    eating = [part for part in parts if part]
    body.append("Eating yesterday: " + " · ".join(eating) if eating else None)
    present = [line for line in body if line]
    text = "\n".join(lines + ([""] + present if present else []))
    return CountdownPush(kind=PushKind.COUNTDOWN, text=text, goal_id=state["goal"]["id"])
