"""The Gain -- an exercise beating its best set of the last 3 weeks (ticket
147a; LVTM-0039).

```
bar(S, E)  = the strongest live set of E in any live Session, finished or
             open, any Card or Program, with occurred_on in [S - 21 days, S)
strength   = timed: seconds; load 0 (bodyweight): reps; loaded: Epley,
             uncapped. A loaded set outranks a bodyweight one; ties go to
             the heavier set
gain(set)  = timed or a bodyweight bar: more reps (seconds) than the bar
             weighted bar: load >= bar's, reps >= 3, estimate > bar's
S has a Gain on E iff any of its live sets of E is one; no bar, no Gain
```

The bar decides how a set is judged, because it is the set being beaten:
against a bar logged at load 0 a loaded set needs only more reps. Every
Gain is therefore strictly stronger than its bar.

A fold over `logged_set`, recomputed on every read: a Gain is not a peak, so
nothing here is stored (LVTM-0006). The estimate judges a Gain and never picks
a load; this module never constructs a model client (LVTM-0033).

The 2-week rule (D6) is per exercise: the window opens at the last Gain, else
at the exercise's first logged Session, and the next Gain is due 14 days on.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction
from typing import NamedTuple

from core.training.bodyweight import is_bodyweight
from core.training.exercises import get_exercise_or_raise, is_timed
from core.training.programs import get_live_program_or_raise, live_cards_for_program
from core.training.progression_e1rm import epley_strength
from core.training.progression_rule import resolve_increment_kind
from core.training.slots import live_slots_for_card

BAR_DAYS = 21
GAIN_DUE_DAYS = 14
MIN_GAIN_REPS = 3
NEXT_GAIN_STEPS = 3


class Lift(NamedTuple):
    load: int
    reps: int


class Bar(NamedTuple):
    lift: Lift
    occurred_on: date


def _strength(lift: Lift, *, timed: bool) -> tuple[bool, Fraction, int]:
    if timed:
        return (False, Fraction(lift.reps), lift.load)
    loaded = lift.load > 0
    measure = epley_strength(lift.load, lift.reps) if loaded else Fraction(lift.reps)
    return (loaded, measure, lift.load)


def _judged_by_reps(bar: Lift, *, timed: bool) -> bool:
    return timed or bar.load == 0


def is_gain(lift: Lift, bar: Lift | None, *, timed: bool) -> bool:
    if bar is None:
        return False
    if _judged_by_reps(bar, timed=timed):
        return lift.reps > bar.reps
    return (
        lift.load >= bar.load
        and lift.reps >= MIN_GAIN_REPS
        and epley_strength(lift.load, lift.reps) > epley_strength(bar.load, bar.reps)
    )


def next_gain(bar: Lift, *, timed: bool, step: int | None) -> list[tuple[int, int]]:
    """The fewest reps that count at the bar's load and at each of the next
    three steps up, as `(load, reps)`. A reps-judged bar needs one more; an
    unknown step names the bar's load alone rather than guess one."""
    if _judged_by_reps(bar, timed=timed):
        return [(bar.load, bar.reps + 1)]
    loads = [bar.load + k * step for k in range(NEXT_GAIN_STEPS + 1)] if step else [bar.load]
    scaled = bar.load * (30 + bar.reps)
    return [(load, max(MIN_GAIN_REPS, scaled // load - 29)) for load in loads]


def _lifts(
    conn: sqlite3.Connection, exercise_id: int, where: str, params: tuple
) -> list[tuple[Lift, date]]:
    rows = conn.execute(
        "SELECT ls.load, ls.reps, s.occurred_on FROM logged_set ls "
        "JOIN prescribed_set ps ON ps.id = ls.prescribed_set_id "
        "JOIN session s ON s.id = ps.session_id "
        "WHERE ps.exercise_id = ? AND ls.voided_at IS NULL AND s.deleted_at IS NULL AND "
        + where + " ORDER BY ls.set_no, ls.id",
        (exercise_id, *params),
    ).fetchall()
    return [(Lift(r["load"], r["reps"]), date.fromisoformat(r["occurred_on"])) for r in rows]


def _timed(conn: sqlite3.Connection, exercise_id: int) -> bool:
    return is_timed(get_exercise_or_raise(conn, exercise_id))


def _bar(conn: sqlite3.Connection, exercise_id: int, start: date, end: date) -> Bar | None:
    """The strongest set with `start <= occurred_on < end`; among equals, the latest."""
    window = _lifts(
        conn, exercise_id, "s.occurred_on >= ? AND s.occurred_on < ?",
        (start.isoformat(), end.isoformat()),
    )
    if not window:
        return None
    timed = _timed(conn, exercise_id)
    lift, on = max(window, key=lambda pair: (_strength(pair[0], timed=timed), pair[1]))
    return Bar(lift, on)


def bar_before(conn: sqlite3.Connection, exercise_id: int, on: date) -> Bar | None:
    """D3: the bar a Session on `on` must beat. Its own day is outside it."""
    return _bar(conn, exercise_id, on - timedelta(days=BAR_DAYS), on)


def bar_as_of(conn: sqlite3.Connection, exercise_id: int, today: date) -> Bar | None:
    """D5: the bar the next Gain must beat, today's sets included."""
    return _bar(conn, exercise_id, today - timedelta(days=BAR_DAYS), today + timedelta(days=1))


def session_gains(conn: sqlite3.Connection, session_id: int, exercise_id: int) -> list[Lift]:
    """The live sets of `exercise_id` in this Session that are Gains, in set order."""
    on = date.fromisoformat(
        conn.execute("SELECT occurred_on FROM session WHERE id = ?", (session_id,)).fetchone()[0]
    )
    bar = bar_before(conn, exercise_id, on)
    if bar is None:
        return []
    timed = _timed(conn, exercise_id)
    lifts = _lifts(conn, exercise_id, "s.id = ?", (session_id,))
    return [lift for lift, _ in lifts if is_gain(lift, bar.lift, timed=timed)]


def finished_gains(conn: sqlite3.Connection, session_id: int) -> list[dict]:
    """The finish receipt's Gains (ticket 158 D1): one item per exercise of the
    Session with a Gain, in the order the exercises first appear, carrying that
    exercise's strongest Gain set (`_strength`; ties go to the later set). Every
    Gain comes from `session_gains`, so the receipt and the Stall rule cannot
    disagree about the same set."""
    rows = conn.execute(
        "SELECT exercise_id FROM prescribed_set WHERE session_id = ? ORDER BY position, id",
        (session_id,),
    ).fetchall()
    out = []
    for exercise_id in dict.fromkeys(r["exercise_id"] for r in rows):
        gains = session_gains(conn, session_id, exercise_id)
        if not gains:
            continue
        exercise = get_exercise_or_raise(conn, exercise_id)
        timed = is_timed(exercise)
        best = max(
            enumerate(gains), key=lambda pair: (_strength(pair[1], timed=timed), pair[0])
        )[1]
        out.append({
            "exercise_id": exercise_id, "name": exercise["name"],
            "load": best.load, "reps": best.reps, "timed": timed,
        })
    return out


def _logged_sessions(conn: sqlite3.Connection, exercise_id: int, today: date) -> list[sqlite3.Row]:
    """Live Sessions on or before `today` with a live set of the exercise, newest first."""
    return conn.execute(
        "SELECT DISTINCT s.id, s.occurred_on FROM session s "
        "JOIN prescribed_set ps ON ps.session_id = s.id "
        "JOIN logged_set ls ON ls.prescribed_set_id = ps.id "
        "WHERE ps.exercise_id = ? AND ls.voided_at IS NULL AND s.deleted_at IS NULL "
        "AND s.occurred_on <= ? ORDER BY s.occurred_on DESC, s.id DESC",
        (exercise_id, today.isoformat()),
    ).fetchall()


def last_gain_on(conn: sqlite3.Connection, exercise_id: int, today: date) -> date | None:
    for session in _logged_sessions(conn, exercise_id, today):
        if session_gains(conn, session["id"], exercise_id):
            return date.fromisoformat(session["occurred_on"])
    return None


def window_start(conn: sqlite3.Connection, exercise_id: int, today: date) -> date | None:
    """The last Gain, else the first day the exercise was logged, else `None`."""
    last = last_gain_on(conn, exercise_id, today)
    if last is not None:
        return last
    sessions = _logged_sessions(conn, exercise_id, today)
    return date.fromisoformat(sessions[-1]["occurred_on"]) if sessions else None


def gain_due_on(conn: sqlite3.Connection, exercise_id: int, today: date) -> date | None:
    start = window_start(conn, exercise_id, today)
    return start + timedelta(days=GAIN_DUE_DAYS) if start is not None else None


def _scope(conn: sqlite3.Connection, program_id: int) -> dict[int, sqlite3.Row]:
    """Each exercise on the Program's live Slots, with its first Slot in Card order."""
    slots: dict[int, sqlite3.Row] = {}
    for card in live_cards_for_program(conn, program_id):
        for slot in live_slots_for_card(conn, card["id"]):
            slots.setdefault(slot["exercise_id"], slot)
    return slots


def _kind(conn: sqlite3.Connection, program_id: int, exercise: sqlite3.Row, bar: Bar | None) -> str:
    if is_timed(exercise):
        return "timed"
    if bar is not None:
        return "bodyweight" if bar.lift.load == 0 else "weighted"
    bodyweight = is_bodyweight(conn, program_id=program_id, exercise_id=exercise["id"], load=0)
    return "bodyweight" if bodyweight else "weighted"


def program_gains(conn: sqlite3.Connection, program_id: int, today: date) -> list[dict]:
    """D8: per exercise on the Program's live Slots, its bar as of `today`, its
    last Gain, when the next one is due, whether that has passed, and the next
    Gain as numbers. The step is the exercise's first Slot's resolved increment."""
    get_live_program_or_raise(conn, program_id)
    out = []
    for exercise_id, slot in _scope(conn, program_id).items():
        exercise = get_exercise_or_raise(conn, exercise_id)
        bar = bar_as_of(conn, exercise_id, today)
        increment_kind, step = resolve_increment_kind(exercise["equipment"], slot["increment"])
        due = gain_due_on(conn, exercise_id, today)
        out.append({
            "exercise_id": exercise_id,
            "name": exercise["name"],
            "kind": _kind(conn, program_id, exercise, bar),
            "bar": None if bar is None else {
                "load": bar.lift.load, "reps": bar.lift.reps, "on": bar.occurred_on.isoformat(),
            },
            "last_gain_on": _iso(last_gain_on(conn, exercise_id, today)),
            "gain_due_on": _iso(due),
            "missed": due is not None and today > due,
            "next_gain": [] if bar is None else next_gain(
                bar.lift, timed=is_timed(exercise), step=step if increment_kind == "load" else None
            ),
        })
    return out


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day is not None else None
