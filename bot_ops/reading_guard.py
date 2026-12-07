"""The Goal-certainty guard shared by the typed and voice Reading paths.

⚠️ Its own reason for existing is that there must be exactly ONE
implementation. A first pass at ticket 36 kept a second copy inside
`bot_ops.execute_voice`, and the two drifted within a single commit: the
copy let a loose name match override the classifier's `goal_id`, so voice
proposed a write the typed path would have refused.
"""
from __future__ import annotations

import sqlite3

from bot_ops.operations import ReadingOperation
from bot_ops.receipts import Question
from core.goals import get_goal_or_raise
from core.units import Unit


def _names_corroborate(said: str, actual: str) -> bool:
    """Whether what the message called the Goal backs up one Goal's name.
    Deliberately loose (case-insensitive containment either way): a failed
    match only ever produces a question, never a wrong write, so the cost
    of being too strict is one extra tap and the cost of being too loose
    is a corrupted Goal (ticket 34 D6 makes the same argument for food
    names).

    ⚠️ Never call this alone to decide a write -- see
    `reading_target_is_certain`, which requires the match to *discriminate*."""
    said, actual = said.strip().lower(), actual.strip().lower()
    return bool(said) and (said in actual or actual in said)


def reading_target_is_certain(
    conn: sqlite3.Connection, op: ReadingOperation
) -> tuple[bool, tuple[str, ...]]:
    """Whether this Reading's Goal is known rather than guessed, plus the
    names of every live measured Goal sharing its unit (for the question).

    ⚠️ **One implementation, two callers.** The typed path
    (`_execute_reading`) and the voice path
    (`bot_ops.execute_voice.build_voice_reading_confirmation`) must agree
    exactly, or voice proposes a write typed capture would refuse -- which
    is what happened when the voice builder carried its own copy of this
    logic (36 D4).

    The rule is *discrimination*, not mere matching. A name must pick out
    the classifier's Goal **and no other**:

    - one Goal uses this unit -> certain, the classifier had no choice to
      get wrong
    - the name matches exactly one sibling, and it is the picked Goal ->
      certain
    - anything else -> ask

    ⚠️ The middle clause is why `_names_corroborate` is not enough on its
    own. Two Goals named "House Down Payment" and "House Renovation Fund"
    are both matched by "house", so the word identifies neither -- yet a
    plain corroboration check against the picked Goal alone returns True
    and writes to whichever one the classifier happened to guess. That is
    the reported bug reached through a narrower door.
    """
    goal = get_goal_or_raise(conn, op.goal_id)
    siblings = tuple(
        r["name"]
        for r in conn.execute(
            "SELECT name FROM goal_live WHERE unit = ? AND measure_kind IS NOT NULL ORDER BY id",
            (goal["unit"],),
        ).fetchall()
    )
    if len(siblings) <= 1:
        return True, siblings
    matched = [name for name in siblings if _names_corroborate(op.goal_name, name)]
    return matched == [goal["name"]], siblings


def ambiguous_reading_question(
    conn: sqlite3.Connection, op: ReadingOperation, siblings: tuple[str, ...]
) -> Question:
    """The one wording both paths ask with. Names the Goals, never their
    ids (38)."""
    unit = Unit(get_goal_or_raise(conn, op.goal_id)["unit"])
    return Question(
        f"❓ Which Goal is this {unit.format(op.amount)} {unit.value} reading for?"
        f"\n   Candidates: {' · '.join(siblings)}",
        op,
    )


