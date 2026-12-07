"""What a Card's live Slots may never become (ticket 153), refused by
`core.training.slots` itself so the Card editor, Block Review, 150's swap and
the seed all get the same answer.

- **One live Slot per exercise per Card (D5).** Progression history is keyed
  by `(card_id, exercise_id)` (`progression._recent_finished_prescribed_sets_
  for_slot`), so two live Slots of one exercise would read one history twice.
  A removed Slot does not count, and another Card's Slot of the same exercise
  is its own history.
- **A Card always has something to do (D6).** `open_session` refuses an empty
  Card, so removing its last live Slot would leave the ring stuck on it.

`SlotConflict` is a `ValueError`, so a caller that only knows `ValueError`
still refuses; the routes answer it 409, as 150's `SwapConflict`.
"""
from __future__ import annotations

import sqlite3


class SlotConflict(ValueError):
    """The write collides with the Card's other live Slots."""


def refuse_second_live_slot(
    conn: sqlite3.Connection, card_id: int, exercise_id: int, *, slot_id: int | None = None
) -> None:
    """Refuse a live Slot of `exercise_id` on `card_id` other than `slot_id`."""
    clash = conn.execute(
        "SELECT id FROM slot_live WHERE card_id = ? AND exercise_id = ? AND id IS NOT ?",
        (card_id, exercise_id, slot_id),
    ).fetchone()
    if clash is not None:
        raise SlotConflict(
            f"card {card_id} already has a live slot ({clash['id']}) for exercise {exercise_id}"
        )


def refuse_emptying_card(conn: sqlite3.Connection, card_id: int) -> None:
    """Refuse removing a Slot, strength or cardio, when it is the Card's last
    live one. A cardio-only Card is not empty (ticket 177 D4): Completeness
    grades its cardio Slots, and `open_session` opens it."""
    live = conn.execute(
        "SELECT (SELECT COUNT(*) FROM slot_live WHERE card_id = ?) "
        "+ (SELECT COUNT(*) FROM cardio_slot_live WHERE card_id = ?)",
        (card_id, card_id),
    ).fetchone()[0]
    if live <= 1:
        raise SlotConflict(f"card {card_id} has no other live slot -- it is the last one")
