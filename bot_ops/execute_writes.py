"""The four private write executors, plus the two receipt helpers.

Split out of `bot_ops/execute.py` to keep that file under the repo's
300-line convention, following the same pattern this ticket already used
for `execute_voice.py` / `execute_actions.py` / `execute_creates.py`.

⚠️ These are the **only** implementations of each write, and both
`execute_operations` (typed capture, immediate) and `confirm_operation`
(voice capture, after a ✅) dispatch into them. Ticket 33's own note is
the rule: "so there is exactly one implementation of each write." If you
add a write path, call these -- never re-implement one.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from fractions import Fraction

from bot_ops.operations import (
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    ReadingOperation,
)
from bot_ops.receipts import ExecutionResult, Question, Receipt
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise, started_by
from core.areas import get_area, get_unsorted_area
from core.economy_level import level
from core.entries import create_entry
from core.goal_readings import current_value, progress
from core.goals import get_goal_or_raise
from core.habit_log import current_streak, log_completion
from core.habits import get_habit_or_raise
from core.items import Kind, create_item_from_classifier
from core.units import Unit


def _format_backfill_date(dt: date, today: date) -> str:
    """Format a date as %a %-d %b (e.g. 'Tue 15 Sep'), but only if it
    differs from today. Returns empty string if same-day."""
    if dt == today:
        return ""
    return f" — {dt.strftime('%a %-d %b').strip()} (backfilled)"


def _get_live_allowance_candidates(
    conn: sqlite3.Connection, unit: str, occurred_on: date
) -> list[str]:
    """Allowances with this unit that have started by occurred_on.

    Filters to only candidates that could actually receive an Entry,
    since offering one that would refuse anyway is worse than offering
    nothing."""
    rows = conn.execute(
        "SELECT id, name FROM allowance_live WHERE unit = ? ORDER BY id",
        (unit,),
    ).fetchall()

    candidate_ids = [r["id"] for r in rows]
    # Filter to started ones
    started = started_by(conn, candidate_ids, occurred_on)

    # Return names in order
    started_set = set(started)
    return [r["name"] for r in rows if r["id"] in started_set]


# ---------------------------------------------------------------------------
# New-row Operations
# ---------------------------------------------------------------------------


def _execute_item(conn: sqlite3.Connection, op: ItemOperation, today: date) -> Receipt:
    if op.area_id is None:
        area_id = get_unsorted_area(conn)["id"]
        area_label = "Unsorted"
    else:
        area_id = op.area_id
        area_row = get_area(conn, area_id)
        if area_row is None:
            raise ValueError(f"Item op names area_id={area_id}, which does not exist")
        area_label = area_row["label"]

    item_id = create_item_from_classifier(conn, Kind(op.item_kind), op.body, area_id, op.due_date)

    text = f'📥 Captured #{item_id}: "{op.body}" → {area_label}'
    if op.due_date:
        text += f" (due {op.due_date})"
    return Receipt(text, "item", item_id)


def _execute_entry(conn: sqlite3.Connection, op: EntryOperation, today: date) -> Receipt | Question:
    if not op.allowance_ids:
        amount_text = Unit(op.unit).format(op.amount)
        occurred_on = date.fromisoformat(op.occurred_on)

        # D2: Get live Allowance candidates that have started, or say there
        # are none (replacing the placeholder "any Allowance").
        candidates_list = _get_live_allowance_candidates(conn, op.unit, occurred_on)
        if not candidates_list:
            # ⚠️ Not a "Candidates:" value -- asking which Allowance it
            # counts against and then answering "none exist" in the same
            # breath is a question with no possible answer. When there is
            # nothing to choose from, state the fact instead of asking.
            return Question(
                f"❓ {amount_text} {op.unit} on {op.occurred_on} — you have no "
                f"Allowance measured in {op.unit}.",
                op,
            )

        text = (
            f"❓ {amount_text} {op.unit} on {op.occurred_on} — which Allowance does this "
            f"count against? Candidates: {', '.join(candidates_list)}"
        )
        return Question(text, op)

    # ⚠️ An Allowance that has not started yet cannot receive an Entry.
    # `create_entry` commits, and only then does receipt-building call
    # `remaining()`, which raises `no version in force` out of
    # `resolve_as_of` -- so the row survives while `bot.py`'s poller
    # swallows the exception and advances the offset. The user sees
    # nothing at all and a phantom Entry is left behind. Filter on
    # `occurred_on`, not `today`: a backfilled Entry belongs to the day
    # it happened.
    occurred_on = date.fromisoformat(op.occurred_on)
    allowance_ids = started_by(conn, op.allowance_ids, occurred_on)
    if not allowance_ids:
        names = ", ".join(op.candidate_names) if op.candidate_names else "it"
        return Question(
            f"❓ {Unit(op.unit).format(op.amount)} {op.unit} on {op.occurred_on} — "
            f"{names} has not started yet, so there is nothing to count it against. "
            f"Log it on or after the start date.",
            op,
        )

    # `create_entry` itself calls `core.repair_hooks.on_backfill`
    # (`advance_xp_high_water` + a coaching-note regeneration queue,
    # ticket 26/30 wiring) -- no separate call needed here.
    entry_id = create_entry(
        conn, op.amount, Unit(op.unit), occurred_on,
        allowance_ids, today, note=op.note,
    )

    names = []
    lines = []
    for allowance_id in allowance_ids:
        allowance = get_allowance_or_raise(conn, allowance_id)
        names.append(allowance["name"])
        rem = remaining(conn, allowance_id, today)
        lines.append(f"{allowance['name']}  {Unit(allowance['unit']).format(rem)} left")

    # D4: Add date when backfilled (occurred_on != today)
    date_text = _format_backfill_date(occurred_on, today)
    header = f"✅ Entry #{entry_id} {Unit(op.unit).format(op.amount)} {op.unit} → {', '.join(names)}{date_text}"
    text = header + "\n" + "\n".join(lines)
    return Receipt(text, "entry", entry_id)


def _execute_completion(conn: sqlite3.Connection, op: CompletionOperation, today: date) -> Receipt | Question:
    if op.habit_id is None:
        # D3: Name the candidates if any match loosely
        candidates = []
        for row in conn.execute("SELECT name FROM habit_live ORDER BY id").fetchall():
            if _names_corroborate(op.habit_name, row["name"]):
                candidates.append(row["name"])

        if candidates:
            candidates_str = '" or "'.join(candidates)
            text = f'❓ Which habit is "{op.habit_name}" — "{candidates_str}"?'
        else:
            text = f'❓ Which habit is "{op.habit_name}"? Nothing matched.'

        return Question(text, op)

    completed_on = date.fromisoformat(op.completed_on)
    # `log_completion` itself calls `core.repair_hooks.on_backfill` -- no
    # separate call needed here (see `_execute_entry`'s identical note).
    completion_id = log_completion(conn, op.habit_id, completed_on, today)

    habit = get_habit_or_raise(conn, op.habit_id)
    streak = current_streak(conn, op.habit_id, today)

    # D4: Add date when backfilled (completed_on != today)
    date_text = _format_backfill_date(completed_on, today)
    text = f"✅ {habit['name']} done{date_text} — streak {streak}"
    return Receipt(text, "habit_completion", completion_id)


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


def _execute_reading(conn: sqlite3.Connection, op: ReadingOperation, today: date) -> Receipt | Question:
    """Write a Reading, or ask when the target Goal is a guess (36).

    ⚠️ The guard is **unit ambiguity**, not magnitude. When exactly one
    live measured Goal uses this unit, the classifier had no choice to get
    wrong and the Reading lands unattended. When several share it, the
    picked Goal must be corroborated by what the message actually called
    it -- otherwise "$500 into savings" silently restates an unrelated
    debt Goal as 99% paid off, which is what happened.

    ⚠️ Corroboration only ever *confirms* `op.goal_id`; a `goal_name`
    matching some **other** Goal is a disagreement between two signals,
    and disagreement is exactly the uncertainty this guard exists to
    catch. Never resolve it by letting the name win -- that would
    reintroduce the same silent misdirected write through a different
    door."""
    certain, siblings = reading_target_is_certain(conn, op)
    if not certain:
        return ambiguous_reading_question(conn, op, siblings)

    from core.goal_readings import add_reading

    goal = get_goal_or_raise(conn, op.goal_id)
    unit = Unit(goal["unit"])

    reading_id = add_reading(
        conn, op.goal_id, op.amount, date.fromisoformat(op.occurred_on), today, note=op.note
    )
    current = current_value(conn, op.goal_id)
    pct = _percent(progress(conn, op.goal_id))
    text = f"📈 {goal['name']}: {unit.format(current)} {unit.value} ({pct}% to target)"
    return Receipt(text, "goal_reading", reading_id)


def _percent(fraction: Fraction) -> int:
    """Exact integer percentage, floored -- never a float (LVTM-0007's
    rule extended to every derived quantity a receipt displays)."""
    scaled = fraction * 100
    return scaled.numerator // scaled.denominator


def _maybe_append_level_up(
    result: ExecutionResult, conn: sqlite3.Connection, today: date, level_before: int
) -> None:
    level_after = level(conn, today)
    if level_after > level_before:
        result.receipts.append(Receipt(f"🎉 Level up! You're now Level {level_after}."))
