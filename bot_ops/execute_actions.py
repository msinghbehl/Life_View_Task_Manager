"""`ActionOperation` handling -- building a human-readable
`PendingConfirmation` prompt (read-only), and performing the actual write
once a tap has confirmed it (04 D10). Split out of `bot_ops.execute`
purely to keep each file under this project's ~300-line convention --
the seam is "new-row Operations" vs. "id-naming Operations", not an
ownership boundary of any kind.

⚠️ `promote` is the one verb whose confirm path writes **nothing at
all** (04 D12) -- it validates the transition is legal by reusing
`core.promote`'s own rule table, then returns a receipt containing a
link to the deep-linked create form. The source Item stays `Open`; it
only flips to `Promoted` when that form is actually submitted, which
calls `core.promote.promote()` from wherever that form's backend lives
(not this phase's job to wire that far).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.ids import EntityTable
from bot_ops.open_tasks import task_label
from bot_ops.operations import ActionOperation, ActionVerb
from bot_ops.receipts import PendingConfirmation, Receipt
from core.allowance_log import add_pause as add_allowance_pause
from core.allowance_log import remaining
from core.allowances import get_allowance_or_raise
from core.entries import void_entry
from core.goal_extensions import extend_goal
from core.goals import get_goal_or_raise
from core.habit_log import add_pause as add_habit_pause
from core.habits import get_habit_or_raise
from core.items import Kind, Status, complete_task, delete_item, get_item_or_raise

# Imported for the exact legality table `core.promote.promote` itself
# checks against -- reused rather than re-derived, per this codebase's
# own established convention of importing a sibling module's internal
# helper across a file split (e.g. `core.habits.correct_schedule`
# importing `core.habit_log._apply_correction_best_streak`).
from core.promote import _LEGAL_PROMOTIONS, PromotedToKind
from core.sources import Source


def build_pending_confirmation(conn: sqlite3.Connection, op: ActionOperation, proposed_date: date | None = None) -> PendingConfirmation:
    """A read-only description of what confirming `op` would do -- never
    writes anything. `bot.py` renders `prompt_text` alongside the
    inline-keyboard buttons that eventually call `confirm_action`/decline.

    `proposed_date` (ticket 42) carries the date when the operation was
    proposed, used when confirming to write against the proposed day
    rather than the tap day."""
    ref = op.ref
    verb = op.verb.value

    if ref.table is EntityTable.ITEM:
        item = get_item_or_raise(conn, ref.id)
        # ⚠️ Ticket 74: the STORED body and due date, so a ✅ reached by
        # name shows which Task it really is, never the model's paraphrase.
        label = f'Item #{ref.id} "{item["body"]}"'
        if item["kind"] == Kind.TASK.value:
            label = "Task " + task_label(item)
    elif ref.table is EntityTable.HABIT:
        habit = get_habit_or_raise(conn, ref.id)
        label = f'Habit #{ref.id} "{habit["name"]}"'
    elif ref.table is EntityTable.ALLOWANCE:
        allowance = get_allowance_or_raise(conn, ref.id)
        label = f'Allowance #{ref.id} "{allowance["name"]}"'
    elif ref.table is EntityTable.GOAL:
        goal = get_goal_or_raise(conn, ref.id)
        label = f'Goal #{ref.id} "{goal["name"]}"'
    else:  # ENTRY
        label = f"Entry #{ref.id}"

    prompt = f"{verb.capitalize()} {label}?"
    if op.verb is ActionVerb.PAUSE:
        # ⚠️ The duration MUST be on the prompt, not just the receipt.
        # "Pause Protein?" reads identically whether it means today or
        # forever, and `pause A13 2026-09-18` used to silently drop the
        # date and pause indefinitely (ticket 86) -- a ✅ that cannot tell
        # the two apart is not a gate. `indefinitely` is spelled out for
        # the same reason: it is the far more consequential of the two and
        # must never be the quiet default.
        if op.argument:
            prompt = f"{prompt[:-1]} until {op.argument} (inclusive)?"
        else:
            prompt = f"{prompt[:-1]} INDEFINITELY, with no end date?"
    if op.verb is ActionVerb.PROMOTE:
        prompt = f"Promote {label} to {op.argument}? Opens a form; nothing is created yet."
    elif op.verb is ActionVerb.EXTEND:
        prompt = f"Extend {label} to {op.argument}? Reason: {op.reason}"
    return PendingConfirmation(op, prompt, proposed_date=proposed_date)


def confirm_action(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    """Perform the one write `op` names, dispatched by `(verb, table)`.
    Raises `ValueError` for any verb/table combination this bot does not
    support -- never silently no-ops."""
    dispatch = {
        (ActionVerb.DONE, EntityTable.ITEM): _confirm_done_item,
        (ActionVerb.DONE, EntityTable.HABIT): _confirm_done_habit,
        (ActionVerb.VOID, EntityTable.ENTRY): _confirm_void_entry,
        (ActionVerb.PAUSE, EntityTable.ALLOWANCE): _confirm_pause_allowance,
        (ActionVerb.PAUSE, EntityTable.HABIT): _confirm_pause_habit,
        (ActionVerb.EXTEND, EntityTable.GOAL): _confirm_extend_goal,
        (ActionVerb.PROMOTE, EntityTable.ITEM): _confirm_promote_item,
        (ActionVerb.DELETE, EntityTable.ITEM): _confirm_delete_item,
    }
    handler = dispatch.get((op.verb, op.ref.table))
    if handler is None:
        raise ValueError(f"{op.verb.value} is not supported for {op.ref.table.value}")
    return handler(conn, op, today)


def _confirm_done_item(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    # `complete_task` itself calls `core.repair_hooks.on_backfill`
    # (`advance_xp_high_water` + a coaching-note regeneration queue) --
    # see that function's own docstring (ticket 26/30 wiring). No
    # separate call needed here.
    complete_task(conn, op.ref.id, completed_on=today)
    item = get_item_or_raise(conn, op.ref.id)
    return Receipt(f'✅ Done: #{op.ref.id} "{item["body"]}"', "item", op.ref.id)


def _confirm_done_habit(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    from bot_ops.execute_writes import completion_receipt_text
    from core.habit_log import current_streak, log_completion

    # `log_completion` itself calls `core.repair_hooks.on_backfill` --
    # see this module's note in `_confirm_done_item` above.
    completion_id = log_completion(conn, op.ref.id, today, today, source=Source.BOT)
    habit = get_habit_or_raise(conn, op.ref.id)
    streak = current_streak(conn, op.ref.id, today)
    # ⚠️ One builder, not a second copy of the wording. This path pins both
    # dates to `today` so it can never backfill -- but ticket 40's date
    # suffix lived only in `execute_writes` and would have been silently
    # missing here the moment that changed.
    return Receipt(
        completion_receipt_text(habit["name"], today, today, streak),
        "habit_completion",
        completion_id,
    )


def _confirm_void_entry(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    linked_allowance_ids = [
        row["allowance_id"]
        for row in conn.execute(
            "SELECT allowance_id FROM entry_allowance WHERE entry_id = ?", (op.ref.id,)
        ).fetchall()
    ]
    # `void_entry` itself calls `core.repair_hooks.on_correction` -- see
    # the note in `_confirm_done_item` above.
    void_entry(conn, op.ref.id, today)

    lines = []
    for allowance_id in linked_allowance_ids:
        allowance = get_allowance_or_raise(conn, allowance_id)
        from core.units import Unit

        rem = remaining(conn, allowance_id, today)
        lines.append(f"{allowance['name']}  {Unit(allowance['unit']).format(rem)} left")
    text = f"🗑 Voided Entry #{op.ref.id}\n" + "\n".join(lines)
    return Receipt(text, "entry", op.ref.id)


def _confirm_pause_allowance(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    paused_until = date.fromisoformat(op.argument) if op.argument else None
    pause_id = add_allowance_pause(conn, op.ref.id, today, paused_until, today)
    allowance = get_allowance_or_raise(conn, op.ref.id)
    until_text = f" until {op.argument}" if op.argument else " indefinitely"
    return Receipt(f"⏸ Paused {allowance['name']}{until_text}", "allowance_pause", pause_id)


def _confirm_pause_habit(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    paused_until = date.fromisoformat(op.argument) if op.argument else None
    pause_id = add_habit_pause(conn, op.ref.id, today, paused_until, today)
    habit = get_habit_or_raise(conn, op.ref.id)
    until_text = f" until {op.argument}" if op.argument else " indefinitely"
    return Receipt(f"⏸ Paused {habit['name']}{until_text}", "habit_pause", pause_id)


def _confirm_extend_goal(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    if op.argument is None:
        raise ValueError("extend requires a new target_date as `argument`")
    new_target_date = date.fromisoformat(op.argument)
    reason = op.reason or "extended via bot"
    extend_goal(conn, op.ref.id, new_target_date, reason, today)
    goal = get_goal_or_raise(conn, op.ref.id)
    return Receipt(
        f"📅 {goal['name']} extended to {op.argument} ({reason})", "goal", op.ref.id
    )


def _confirm_promote_item(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    """Creates nothing (04 D12): validates the transition using
    `core.promote`'s own legality table, then hands back a link. The
    source Item's status is never touched here."""
    if op.argument is None:
        raise ValueError("promote requires a target kind as `argument`")

    item = get_item_or_raise(conn, op.ref.id)
    source_kind = Kind(item["kind"])
    source_status = Status(item["status"])
    if source_status in (Status.PROMOTED, Status.DELETED):
        raise ValueError(f"item {op.ref.id} is already {source_status.value} and cannot be promoted again")

    try:
        target_kind = PromotedToKind(op.argument.strip().capitalize())
    except ValueError as exc:
        raise ValueError(f"unknown promote target kind {op.argument!r}") from exc

    if (source_kind, target_kind) not in _LEGAL_PROMOTIONS:
        raise ValueError(f"{source_kind.value} -> {target_kind.value} is not a legal Promote transition")

    link = f"/create?from={op.ref.id}&kind={target_kind.value.lower()}"
    text = f"🔗 Open the form to finish: {link}\n#{op.ref.id} stays Open until you submit it."
    return Receipt(text, "item", op.ref.id)


def _confirm_delete_item(conn: sqlite3.Connection, op: ActionOperation, today: date) -> Receipt:
    item = get_item_or_raise(conn, op.ref.id)
    delete_item(conn, op.ref.id)
    return Receipt(f'🗑 Deleted #{op.ref.id} "{item["body"]}"', "item", op.ref.id)
