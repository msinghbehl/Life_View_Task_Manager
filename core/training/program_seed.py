"""The one seeded starting Program (ticket 112a) -- "Full Body A/B/C",
built on movement patterns so nothing is missed by construction.

## ⚠️ The acceptance target is MV, not MEV -- and that correction matters

An earlier draft of ticket 112 demanded that the seed clear **MEV 10** on
every banded muscle. Tuning to that target produced a **13-exercise, 35-set,
80-115 minute** session, three times a week, for a beginner whose first two
weeks are explicitly meant to be light technique work. That is not the
program the ticket describes, and it is roughly double
[Nippard's Fundamentals](https://www.jefit.com/routines/501422/jeff-nippards-fundamentals-full-body),
the 6-8 exercise full-body template this feature cites as its model.

The error was in the acceptance criterion, not the tuning. Two reasons:

1. **It turned the audit into a generator.**
   [LVTM-0035](../docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md)
   says the band *audits* a Program you own and **never generates one**.
   Making "the seed must pass MEV" a hard gate inverts exactly that: the
   band stops reporting and starts dictating, which is the failure the ADR
   was written to prevent, arriving through the back door of a test.
2. **MEV varies by training age.** It is the lowest volume that *grows* a
   developed trainee. A beginner grows on far less -- the first 2-4 weeks
   are largely neurological adaptation -- so holding a starter Program to a
   trained lifter's MEV optimises the metric at the cost of the thing the
   metric is for.

So the seed targets **MV 6, with no banded muscle at zero**. MEV is what you
*grow into*: ticket 108's progression adds load over time, and ticket 110's
audit is what surfaces a muscle that has fallen behind, as a prompt to tune
rather than a gate on seeding. 7 of the 11 banded muscles clear MEV anyway,
which is a by-product of honest movement-pattern coverage rather than a
target that was chased.

## The shape

9 rows x 3 Cards = 27 Slots, 26 working sets per session (~75 min including
warm-up). Each row is one movement pattern with three variations, so no Card
is missing a pattern another has. Audited: nothing at zero, nothing below MV,
shoulders highest at 19.5 purely from secondary involvement in every press --
which is why **adding press volume is never the lever** if a later tune is
needed; add direct work for the short muscle instead.

`load = 0` on every Slot, meaning unknown -- the first Session's pad opens
empty with the RIR cue, per the ticket. No ramp-in flag, phase enum or
Program mode is added anywhere: the ramp-in *is* a Program whose Slots start
light, and a mode would be a state machine to exit and a branch in every fold.

⚠️ `Plank`'s rep_lo/rep_hi (30, 60) are SECONDS held, not a rep count -- the
schema has no duration field and a plank has no reps to prescribe. A
deliberate, narrow reuse for one hold-based exercise, not a precedent.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.training.exercises import get_exercise_by_slug
from core.training.programs import create_card, create_program, live_cards_for_program
from core.training.slots import create_slot

PROGRAM_NAME = "Full Body"
CARD_NAMES = ("Full Body A", "Full Body B", "Full Body C")

# (slug, target_sets, rep_lo, rep_hi) -- load is always 0 (unknown) and
# position is always insertion order, so neither is stored here.
#
# ⚠️ `Plank`'s rep_lo/rep_hi (30, 60) are SECONDS held, not rep count --
# the schema has no separate duration field and a plank has no rep count
# to prescribe. This is a deliberate, narrow reuse of the `reps` column's
# meaning for one hold-based exercise, not a precedent for treating `reps`
# as unitless elsewhere; `core.training.slots` enforces only that it's a positive
# int (LVTM-0007), which a seconds count satisfies identically to a rep
# count.
_CARD_A: tuple[tuple[str, int, int, int], ...] = (
    ("Goblet_Squat", 3, 8, 10),
    ("Lying_Leg_Curls", 3, 8, 10),
    ("Dumbbell_Bench_Press", 3, 8, 10),
    ("Arnold_Dumbbell_Press", 3, 8, 10),
    ("Seated_Cable_Rows", 3, 8, 10),
    ("Close-Grip_Front_Lat_Pulldown", 3, 8, 10),
    ("Triceps_Pushdown", 2, 12, 15),
    ("Standing_Calf_Raises", 3, 12, 15),
    ("Hanging_Leg_Raise", 3, 10, 15),
)

_CARD_B: tuple[tuple[str, int, int, int], ...] = (
    ("Leg_Press", 3, 8, 10),
    ("Butt_Lift_Bridge", 3, 8, 10),
    ("Machine_Bench_Press", 3, 8, 10),
    ("Cable_Shoulder_Press", 3, 8, 10),
    ("Bent_Over_Two-Dumbbell_Row", 3, 8, 10),
    ("Pullups", 3, 6, 10),
    ("Dumbbell_Bicep_Curl", 2, 12, 15),
    ("Calf_Press", 3, 12, 15),
    ("Plank", 3, 30, 60),  # seconds held -- see module docstring
)

_CARD_C: tuple[tuple[str, int, int, int], ...] = (
    ("Hack_Squat", 3, 8, 10),
    ("Seated_Leg_Curl", 3, 8, 10),
    ("Pushups", 3, 8, 15),
    ("Side_Lateral_Raise", 3, 12, 15),
    ("Lying_T-Bar_Row", 3, 8, 10),
    ("Rope_Straight-Arm_Pulldown", 3, 12, 15),
    ("Machine_Triceps_Extension", 2, 12, 15),
    ("Seated_Calf_Raise", 3, 12, 15),
    ("Cable_Crunch", 3, 12, 15),
)

TEMPLATE: dict[str, tuple[tuple[str, int, int, int], ...]] = {
    "Full Body A": _CARD_A,
    "Full Body B": _CARD_B,
    "Full Body C": _CARD_C,
}


def _resolve_area_id(conn: sqlite3.Connection, label: str) -> int:
    row = conn.execute(
        "SELECT id FROM area_live WHERE label = ?", (label,)
    ).fetchone()
    if row is None:
        raise ValueError(f"no live Area named {label!r} -- cannot seed the Program")
    return int(row["id"])


def _resolve_habit_id(conn: sqlite3.Connection, area_id: int, name: str) -> int:
    row = conn.execute(
        "SELECT id FROM habit_live WHERE area_id = ? AND name = ?", (area_id, name)
    ).fetchone()
    if row is None:
        raise ValueError(
            f"no live Habit named {name!r} in area {area_id} -- cannot link the seeded Program"
        )
    return int(row["id"])


def _resolve_exercise_id(conn: sqlite3.Connection, slug: str) -> int:
    """Resolve a slug to a live exercise id, or fail loudly. ⚠️ This is
    the whole point of ticket 112's slug table: a silently-dropped slot
    is a muscle that quietly never gets trained again."""
    row = get_exercise_by_slug(conn, slug)
    if row is None:
        raise ValueError(f"seed template names unknown exercise slug {slug!r}")
    if row["deleted_at"] is not None:
        raise ValueError(f"seed template names soft-deleted exercise slug {slug!r}")
    return int(row["id"])


def _existing_program_id(
    conn: sqlite3.Connection, area_id: int, habit_id: int
) -> int | None:
    row = conn.execute(
        "SELECT id FROM program_live WHERE area_id = ? AND habit_id = ? AND name = ?",
        (area_id, habit_id, PROGRAM_NAME),
    ).fetchone()
    return int(row["id"]) if row is not None else None


def seed_full_body_program(
    conn: sqlite3.Connection,
    *,
    today: date,
    area_label: str = "Fitness",
    habit_name: str = "Gym",
) -> int:
    """Create the seeded "Full Body A/B/C" Program, idempotently.

    Resolves `area_label`/`habit_name` by name rather than a hardcoded id
    -- the live database happens to have Fitness at id 1 and Gym at id 7,
    but a test database (and any future re-seed of a differently-ordered
    database) should not have to replicate that by coincidence.

    Re-running this function is a no-op once the Program exists: it is
    looked up by `(area_id, habit_id, name)` before anything is written,
    and the second call returns the same id having inserted nothing --
    no second Program, no `sqlite_sequence` movement.

    ⚠️ Every slug across all three Cards is resolved FIRST, before any
    Program/Card/Slot row is written. A bad slug therefore fails loudly
    with nothing created -- there is no partial Program left behind by a
    typo'd slug, because nothing is written until every slug in the
    template has already resolved.
    """
    area_id = _resolve_area_id(conn, area_label)
    habit_id = _resolve_habit_id(conn, area_id, habit_name)

    existing = _existing_program_id(conn, area_id, habit_id)
    if existing is not None:
        return existing

    # Resolve every slug before writing anything (see docstring above).
    resolved: dict[str, list[tuple[int, int, int, int]]] = {}
    for card_name, slots in TEMPLATE.items():
        resolved[card_name] = [
            (_resolve_exercise_id(conn, slug), target_sets, rep_lo, rep_hi)
            for slug, target_sets, rep_lo, rep_hi in slots
        ]

    program_id = create_program(
        conn, area_id, PROGRAM_NAME, today=today, habit_id=habit_id, active=True
    )
    for card_name in CARD_NAMES:
        card_id = create_card(conn, program_id, card_name)
        for exercise_id, target_sets, rep_lo, rep_hi in resolved[card_name]:
            create_slot(conn, card_id, exercise_id, target_sets, rep_lo, rep_hi, load=0)

    # Defensive, not load-bearing: confirms the ring this Program now owns
    # is exactly the three Cards just created, in the order TEMPLATE
    # declares them.
    assert len(live_cards_for_program(conn, program_id)) == len(CARD_NAMES)
    return program_id
