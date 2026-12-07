"""The minimal weekly-sets-per-muscle fold needed to test ticket 112's
seeded Program against LVTM-0035's volume band.

⚠️ **Ticket 110 grew its own real surface into `core/training/coverage_logged.py`,
a sibling module, rather than here.** The two answer different questions
and this file's own functions are unchanged by that growth:

- `weekly_coverage`/`audit_program` (here, 112a) ask "does the Program's
  own *prescription* clear the band" -- a static property of the
  template, projected forward as `target_sets * card_weekly_frequency`.
  `tests/test_coverage.py`'s seeded-Program regression suite exercises
  exactly this, proving ticket 112's seed is sound on paper before a
  single Session has ever been logged.
- `logged_coverage`/`audit_coverage` (`core/training/coverage_logged.py`, 110) ask
  the real question instead -- "what did the band actually see this
  week/month" -- by folding over **finished Sessions' logged sets**, per
  that ticket's own fold definition. `GET /coverage` and the Area-page
  panel both read that module, not this one.

Kept as two files rather than one past this project's ~300-line
convention (CLAUDE.md), mirroring `core/training/programs.py`/`core/training/slots.py`'s
own split for the identical reason.

## The band is not uniform across all 17 dataset muscles

Ticket 112's pre-verification found `forearms`/`neck`/`traps`/
`lower back`/`abductors`/`adductors` are support muscles trained only
indirectly by design -- banding them makes `forearms 2.0` read "BELOW MV"
forever, a permanent false alarm. `BANDED_MUSCLES` is the 11 primary
trained groups the band actually applies to; everything else is still
reported (`weekly_coverage` returns every muscle the Program touches) but
never classified as below/above anything. This refines LVTM-0035's "one
seeded default band per muscle group" sentence -- amended in the ADR
itself, 2026-10-01, to record this split.

## The fold, per LVTM-0035

    weekly_sets(muscle) = sum over every live Slot on every live Card,
                           of target_sets * card_weekly_frequency,
                           weighted 1.0 for a primary muscle, 0.5 for a
                           secondary one (a declared convention, not a
                           measurement -- ADR 0035).

`card_weekly_frequency` is how many times per week a given Card actually
runs. For the one Program this ticket seeds, that is exactly 1: the
linked Habit's `n_per_week` (3) divided evenly across its 3 live Cards.
This module computes that generally (a linked Habit's current
`n_per_week`, divided across however many live Cards the Program has)
rather than hardcoding "3 cards, 3x/week" -- but it does NOT attempt
110's harder problem of a weekday-set Habit, an unlinked Program, or a
Habit whose Cards don't divide evenly; all three fall back to "assume
each Card runs once a week", which is correct for the seeded Program and
explicitly not a general solution (see `_card_weekly_frequency`'s own
docstring).

All Fraction arithmetic throughout -- never a float -- matching
`core.versions`'s own rule for any derived figure this system treats as
authoritative.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from core.habits import schedule_versions_for
from core.training.programs import get_program_or_raise, live_cards_for_program
from core.training.slots import live_slots_for_card
from core.versions import resolve_as_of

BANDED_MUSCLES = frozenset({
    "chest", "lats", "middle back", "shoulders", "biceps", "triceps",
    "quadriceps", "hamstrings", "glutes", "calves", "abdominals",
})

# Renaissance Periodization landmarks (ADR 0035): MEV is the lowest
# volume that grows, MAV the top of the productive range. One band for
# every banded muscle, deliberately -- RP's public article gives no
# per-muscle table, and inventing one would be exactly the confident
# fabrication LVTM-0035 refuses to produce.
# ⚠️ MV, not MEV, is what a SEEDED starter Program is held to -- see
# `core.training.program_seed`'s docstring. MEV is the lowest volume that grows a
# *developed* trainee; holding a beginner's first Program to it produced a
# 13-exercise, 80-115 minute session, and made the band GENERATE the Program
# rather than audit it, which LVTM-0035 exists to forbid.
MV = 6
MEV = 10
MAV = 20

ROLE_WEIGHT = {"primary": Fraction(1), "secondary": Fraction(1, 2)}


def _card_weekly_frequency(
    conn: sqlite3.Connection, program: sqlite3.Row, card_count: int, *, today: date
) -> Fraction:
    """How many times per week ONE live Card of this Program runs.

    Resolves the linked Habit's current `n_per_week` (as-of `today`, per
    LVTM-0024) and divides it evenly across `card_count`. Falls back to
    `Fraction(1)` -- "assume each Card runs once a week" -- when there is
    no linked Habit, the Habit uses `weekday_set` scheduling, or
    `card_count` is zero; a general reconciliation of Card frequency
    against an arbitrary schedule kind is ticket 110's problem, not
    this helper's. This fallback is exactly right for the seeded Program
    (3 Cards, a 3x/week linked Habit) and is documented as a narrowing,
    not a general solution.
    """
    if card_count == 0 or program["habit_id"] is None:
        return Fraction(1)
    versions = schedule_versions_for(conn, program["habit_id"])
    version = resolve_as_of(versions, today)
    if version["schedule_kind"] != "n_per_week" or version["n_per_week"] is None:
        return Fraction(1)
    return Fraction(int(version["n_per_week"]), card_count)


def weekly_coverage(
    conn: sqlite3.Connection, program_id: int, *, today: date
) -> dict[str, Fraction]:
    """Weekly sets per muscle for every live Card/Slot of `program_id`,
    primary weighted 1.0 and secondary 0.5. Every `BANDED_MUSCLES` entry
    is present even at `Fraction(0)` -- a muscle this Program never
    trains must still show up as a gap, not silently vanish from the
    result (ticket 112's whole point: a dropped slot must never go
    unnoticed)."""
    program = get_program_or_raise(conn, program_id)
    cards = live_cards_for_program(conn, program_id)
    frequency = _card_weekly_frequency(conn, program, len(cards), today=today)

    totals: dict[str, Fraction] = {muscle: Fraction(0) for muscle in BANDED_MUSCLES}
    for card in cards:
        for slot in live_slots_for_card(conn, card["id"]):
            weekly_sets = Fraction(int(slot["target_sets"])) * frequency
            muscles = conn.execute(
                "SELECT muscle, role FROM exercise_muscle WHERE exercise_id = ?",
                (slot["exercise_id"],),
            ).fetchall()
            for row in muscles:
                weight = ROLE_WEIGHT[row["role"]]
                totals[row["muscle"]] = totals.get(row["muscle"], Fraction(0)) + weekly_sets * weight
    return totals


def audit_program(
    conn: sqlite3.Connection, program_id: int, *, today: date
) -> dict[str, dict[str, object]]:
    """`weekly_coverage`, classified against the band. Each entry is
    `{"weekly_sets": Fraction, "status": "below_mev" | "in_band" |
    "above_mav" | "unbanded"}`. A banded muscle's status is always one of
    the first three; a support muscle (present only if the Program
    happens to train it at all) is always "unbanded" -- it is reported,
    never flagged."""
    totals = weekly_coverage(conn, program_id, today=today)
    result: dict[str, dict[str, object]] = {}
    for muscle, weekly_sets in totals.items():
        if muscle not in BANDED_MUSCLES:
            status = "unbanded"
        elif weekly_sets < MEV:
            status = "below_mev"
        elif weekly_sets > MAV:
            status = "above_mav"
        else:
            status = "in_band"
        result[muscle] = {"weekly_sets": weekly_sets, "status": status}
    return result
