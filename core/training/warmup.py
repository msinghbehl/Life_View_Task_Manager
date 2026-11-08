"""Warm-up ramp, worked out from the working load (ticket 131; LVTM-0007).

Display only. A warm-up is never a `logged_set`, so Completeness (LVTM-0034),
coverage and progression never read anything here. Nothing is stored: the
ramp is a fold over the frozen `prescribed_set.load` (LVTM-0032) and the
Slot's step, recomputed on every read.

```
compound + load > 0 + equipment that carries load -> two rungs:
    50% x 8, then 75% x 4 of the working load,
    each rounded DOWN to the step and dropped if it rounds to 0, repeats
    the rung before it, or reaches the working load.
anything else (isolation, body only, bands, NULL equipment, load 0) -> []
```

`warmup_ramp` is pure. `session_warmups` is the one DB read in this module
and it only reads the frozen prescription plus the live Slot's step.
"""
from __future__ import annotations

import sqlite3

from core.training.exercises import get_exercise_or_raise
from core.training.progression import _live_slot_increment_for
from core.training.progression_rule import LOAD_INCREMENT_BY_EQUIPMENT, REPS_ONLY_EQUIPMENT

# (percent of the working load, reps), in ascending order of load.
WARMUP_RUNGS: tuple[tuple[int, int], ...] = ((50, 8), (75, 4))

# A machine, cable or kettlebell has no known smallest jump (see
# progression_rule); 5 lb (50, LVTM-0007's scale) is the fallback step.
DEFAULT_WARMUP_STEP = 50


def _validate_step(step: int | None) -> None:
    if step is None:
        return
    if isinstance(step, bool) or not isinstance(step, int) or step <= 0:
        raise ValueError("step must be None or a positive scaled int (LVTM-0007)")


def warmup_ramp(
    *,
    load: int,
    mechanic: str | None,
    equipment: str | None,
    step: int | None,
) -> list[dict]:
    """The warm-up sets for one working set, as `{"load", "reps"}` dicts.

    `step` is the Slot's own `increment` override (`None` when unset). When
    it is `None` the equipment-class step applies, then `DEFAULT_WARMUP_STEP`.
    Every rung is rounded down, so a warm-up never sits above the working
    load it leads into.
    """
    _validate_step(step)
    if mechanic != "compound" or load <= 0:
        return []
    if equipment is None or equipment in REPS_ONLY_EQUIPMENT:
        return []

    rounding = step or LOAD_INCREMENT_BY_EQUIPMENT.get(equipment, DEFAULT_WARMUP_STEP)
    ramp: list[dict] = []
    previous = 0
    for percent, reps in WARMUP_RUNGS:
        rung = (load * percent // 100) // rounding * rounding
        if rung <= 0 or rung <= previous or rung >= load:
            continue
        ramp.append({"load": rung, "reps": reps})
        previous = rung
    return ramp


def session_warmups(conn: sqlite3.Connection, session_id: int) -> dict[int, list[dict]]:
    """`prescribed_set.id` -> that line's warm-up ramp, for one Session.

    Reads the FROZEN `prescribed_set.load` (never the live Slot's load), and
    the live Slot's `increment` only for the step, the same lookup
    `progression.session_progression` makes.
    """
    session = conn.execute(
        "SELECT card_id FROM session WHERE id = ?", (session_id,)
    ).fetchone()
    card_id = session["card_id"] if session is not None else None
    rows = conn.execute(
        "SELECT id, exercise_id, load FROM prescribed_set WHERE session_id = ? ORDER BY position, id",
        (session_id,),
    ).fetchall()

    warmups: dict[int, list[dict]] = {}
    for row in rows:
        exercise = get_exercise_or_raise(conn, row["exercise_id"])
        step = (
            _live_slot_increment_for(conn, card_id, row["exercise_id"])
            if card_id is not None
            else None
        )
        warmups[row["id"]] = warmup_ramp(
            load=row["load"],
            mechanic=exercise["mechanic"],
            equipment=exercise["equipment"],
            step=step,
        )
    return warmups
