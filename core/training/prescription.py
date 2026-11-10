"""The next prescription a Slot opens a Session at (ticket 129; LVTM-0033
amended; migration `0040_slot_seed.sql`).

The Slot is the **seed**: what a Session opens at when no finished Session of
its (card, exercise) pair exists after the Slot was last set by hand. Once one
does, the progression fold (`core.training.progression.progress_for_slot`)
reads that Session and says where you are:

```
next_prescription(slot):
    last = most recent FINISHED, non-voided Session of this Slot's pair
           with id > slot.seeded_after_session_id
    if last is None:            -> the Slot's own values        (the seed)
    r = progress_for_slot(slot) -- the fold over last's frozen prescribed_set
    if r.status in (progress, calibrating):
                                -> last's target_sets, r.next_rep_lo,
                                   r.next_rep_hi, r.next_load
                                   (calibrating, ticket 139: the weight it
                                   settled, with the rep range unchanged)
    else (hold, needs_increment): -> last's frozen prescription, unchanged
```

Pure read: nothing is written here. The rule is not copied -- the verdict
comes from `progress_for_slot`, the one place it is computed.
"""
from __future__ import annotations

import sqlite3

from core.training.progression import _recent_finished_prescribed_sets_for_slot, progress_for_slot


def _prescription(target_sets: int, rep_lo: int, rep_hi: int, load: int) -> dict:
    return {"target_sets": target_sets, "rep_lo": rep_lo, "rep_hi": rep_hi, "load": load}


def next_prescription(conn: sqlite3.Connection, slot: sqlite3.Row) -> dict:
    """`{target_sets, rep_lo, rep_hi, load}` for the next Session of `slot`.
    `slot` is a Slot row (`slot` or `slot_live`), read as it is right now."""
    recent = _recent_finished_prescribed_sets_for_slot(conn, slot, limit=1)
    if not recent:
        return _prescription(slot["target_sets"], slot["rep_lo"], slot["rep_hi"], slot["load"])

    last = recent[0]
    result = progress_for_slot(conn, slot["id"])
    if result["status"] in ("progress", "calibrating"):
        return _prescription(
            last["target_sets"], result["next_rep_lo"], result["next_rep_hi"], result["next_load"]
        )
    return _prescription(last["target_sets"], last["rep_lo"], last["rep_hi"], last["load"])
