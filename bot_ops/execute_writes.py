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

from bot_ops.open_tasks import repeat_offer
from bot_ops.operations import (
    CompletionOperation,
    EntryOperation,
    ItemOperation,
    ReadingOperation,
)
from bot_ops.reading_guard import (
    _names_corroborate,
    ambiguous_reading_question,
    reading_target_is_certain,
)
from bot_ops.receipts import ExecutionResult, Question, Receipt
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise, started_by
from core.areas import get_area, get_unsorted_area
from core.economy.level import level
from core.entries import create_entry
from core.goal_readings import current_value, measured_goals_awaiting_reading, progress
from core.goals import get_goal_or_raise
from core.habit_log import current_streak, log_completion
from core.habits import get_habit_or_raise
from core.items import Kind, create_item_from_classifier
from core.sources import Source
from core.units import Unit


# Above this many loose matches, listing them is less useful than saying
# how many there are (ticket 38 D3, tightened in review).
_MAX_NAMED_CANDIDATES = 4


def _format_backfill_date(dt: date, today: date) -> str:
    """Format a date as %a %-d %b (e.g. 'Tue 15 Sep'), but only if it
    differs from today. Returns empty string if same-day."""
    if dt == today:
        return ""
    return f" — {dt.strftime('%a %-d %b').strip()} (backfilled)"


def completion_receipt_text(
    habit_name: str, completed_on: date, today: date, streak: int
) -> str:
    """The one wording for a logged completion.

    Public because `bot_ops.execute_actions` builds the same receipt for
    the inline "✅ Done" button and must not carry a second copy -- ticket
    40's date suffix existed only here, and would have been silently
    missing from that path the day it learned to backdate."""
    return f"✅ {habit_name} done{_format_backfill_date(completed_on, today)} — streak {streak}"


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

    item_id = create_item_from_classifier(
        conn, Kind(op.item_kind), op.body, area_id, op.due_date, today=today
    )

    text = f'📥 Captured #{item_id}: "{op.body}" → {area_label}'
    if op.due_date:
        text += f" (due {op.due_date})"
    # Ticket 74 D4: captured regardless; a repeat of one open Task gets a fix.
    suffix, buttons = repeat_offer(conn, item_id, op.item_kind, op.repeat_of)
    return Receipt(text + suffix, "item", item_id, buttons=buttons)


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
        allowance_ids, today, note=op.note, source=Source.BOT,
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

        if len(candidates) > _MAX_NAMED_CANDIDATES:
            # ⚠️ A short word ("a") matches almost every Habit under
            # containment, and naming twenty of them is less usable than
            # naming none -- the question stops being answerable at a
            # glance, which was the whole complaint. Say how many and ask
            # for a longer name instead.
            text = (
                f'❓ "{op.habit_name}" matches {len(candidates)} habits — '
                "can you give me more of the name?"
            )
        elif candidates:
            candidates_str = '" or "'.join(candidates)
            text = f'❓ Which habit is "{op.habit_name}" — "{candidates_str}"?'
        else:
            text = f'❓ Which habit is "{op.habit_name}"? Nothing matched.'

        return Question(text, op)

    completed_on = date.fromisoformat(op.completed_on)
    # `log_completion` itself calls `core.repair_hooks.on_backfill` -- no
    # separate call needed here (see `_execute_entry`'s identical note).
    completion_id = log_completion(conn, op.habit_id, completed_on, today, source=Source.BOT)

    habit = get_habit_or_raise(conn, op.habit_id)
    streak = current_streak(conn, op.habit_id, today)

    text = completion_receipt_text(habit["name"], completed_on, today, streak)

    # ⚠️ A measurement Habit that records no measurement is a tick with no
    # data behind it. "Log weight" was completed on four consecutive days
    # and `goal_reading` stayed empty, so the weight Goal still read its
    # start value and its chart had nothing to draw.
    #
    # The ask rides this receipt rather than becoming a push: LVTM-0015
    # allows a fact caused by a write to travel on that write's own
    # receipt, and reserves pushes for questions nothing else will
    # re-announce. Saying the number in the same message ("weighed in,
    # 213 lbs") writes the Reading first, so this never asks twice.
    for goal in measured_goals_awaiting_reading(conn, op.habit_id, completed_on):
        unit = Unit(goal["unit"])
        text += (
            f"\n\n📏 What did it read? Reply with the number for "
            f"{goal['name']} ({unit.value.lower()})."
        )
    return Receipt(text, "habit_completion", completion_id)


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
        conn, op.goal_id, op.amount, date.fromisoformat(op.occurred_on), today,
        note=op.note, source=Source.BOT,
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
