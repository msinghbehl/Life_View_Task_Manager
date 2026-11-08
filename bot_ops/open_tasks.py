"""Open Tasks in the classifier's view (ticket 74).

Before this the model saw Areas, Habits, Allowances, Goals and Foods but
no Items at all, so a second "run the dishwasher" could only be a new
capture and "done 7" attached itself to Habit 7, the only 7 it could see.

The rules, each decided with the user:

- **D1** every open Task is listed, uncapped. A cap would drop the oldest
  silently, and a "done" for one of those would become exactly the
  duplicate capture this ticket exists to remove.
- **D3** the model *nominates* every open Task a message could mean; code
  decides. Nominations are re-checked against the live list here, so a
  model that over-nominates can only produce a question, never a wrong
  completion. One fit is a ✅ `ActionOperation`; two or more ask.
- **D4** a capture that repeats an open Task is never held back. It lands
  at once, and exactly one fit earns its receipt a stateless button.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Sequence

from bot_ops.ids import EntityRef, EntityTable
from bot_ops.operations import ActionOperation, ActionVerb, TaskChoiceOperation
from bot_ops.receipts import Question

# A Telegram inline button's label is cut off long before this; keeping
# the whole body would only push the due date out of sight.
_LABEL_BODY_CHARS = 40


def load_open_tasks(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every live, Open Task, oldest first. Ideas and Notes never reach
    Done, so they can never be a candidate and are not listed."""
    return conn.execute(
        "SELECT id, body, due_date FROM item_live "
        "WHERE kind = 'Task' AND status = 'Open' ORDER BY id"
    ).fetchall()


def task_label(task: sqlite3.Row, *, short: bool = False) -> str:
    body = task["body"]
    if short and len(body) > _LABEL_BODY_CHARS:
        body = body[: _LABEL_BODY_CHARS - 1] + "…"
    due = f" (due {task['due_date']})" if task["due_date"] else ""
    return f'#{task["id"]} "{body}"{due}'


def task_lines(tasks: Sequence[sqlite3.Row]) -> str:
    return "\n".join(
        f"- {t['id']}: {t['body']}" + (f" (due {t['due_date']})" if t["due_date"] else "")
        for t in tasks
    ) or "(none open)"


# ⚠️ Single braces: this is substituted INTO the prompt's f-string as a
# value, never formatted itself.
TASK_SPEC = """- task_done: {"type": "task_done", "said": str, "candidates": [int, ...]}
  Emit this when the message says an EXISTING open Task (listed under
  "Open Tasks" below) is DONE -- "done with the dishwasher", "finished
  the report", "ran the dishwasher", "mark the dishwasher task done".
  "said" is how the message named it. Put EVERY open Task it could mean
  into "candidates", by its number -- not only your best guess. The
  system checks them and asks when more than one fits. Do NOT also emit
  an item for it. If no open Task below could be meant, it is not a
  task_done: handle the message as you otherwise would.
  ⚠️ A message that reads as a NEW to-do ("run the dishwasher", "call the
  bank tomorrow") is an `item`, even when a similar Task is already open.
  Capture it, and add to that item "repeat_of": [int, ...], the open
  Tasks it may repeat. The user is offered a one-tap fix.
  ⚠️ A message naming a Task by its number ("done 7") is an `action` with
  ref "7", never a task_done."""


def valid_candidates(raw: object, open_ids: set[int]) -> tuple[int, ...]:
    """The model's nominations that name a live open Task, in its order,
    each once. Anything else is dropped rather than refused: nominating
    widely is what the prompt asks for, so a stray id is expected noise,
    not a malformed response worth a retry."""
    if not isinstance(raw, list):
        return ()
    kept: list[int] = []
    for value in raw:
        try:
            task_id = int(str(value).lstrip("#"))
        except ValueError:
            continue
        if task_id in open_ids and task_id not in kept:
            kept.append(task_id)
    return tuple(kept)


def parse_task_done(
    op: dict, open_ids: set[int]
) -> ActionOperation | TaskChoiceOperation | None:
    """`None` when no nomination survives: ordinary handling then applies,
    and an otherwise-empty message gets ticket 41's held-and-/retry reply."""
    candidates = valid_candidates(op.get("candidates"), open_ids)
    if not candidates:
        return None
    if len(candidates) == 1:
        return ActionOperation(ActionVerb.DONE, EntityRef(EntityTable.ITEM, candidates[0]))
    return TaskChoiceOperation(said=str(op.get("said", "")).strip(), candidates=candidates)


def _live_open(conn: sqlite3.Connection, ids: Iterable[int]) -> list[sqlite3.Row]:
    wanted = set(ids)
    return [t for t in load_open_tasks(conn) if t["id"] in wanted]


def task_choice_question(conn: sqlite3.Connection, op: TaskChoiceOperation) -> Question:
    """One button per Task still open, each naming it in full. The tap is
    the confirmation, exactly as a Reminder's `[✅ Done]` is."""
    tasks = _live_open(conn, op.candidates)
    said = f' "{op.said}"' if op.said else ""
    text = f"❓ Which Task did you finish?{said} fits {len(tasks)} open Tasks:"
    buttons = tuple((task_label(t, short=True), f"taskdone:{t['id']}") for t in tasks)
    return Question(text, op, buttons=buttons)


def repeat_offer(
    conn: sqlite3.Connection, new_id: int, item_kind: str, repeat_of: Sequence[int]
) -> tuple[str, tuple[tuple[str, str], ...]]:
    """`(receipt suffix, buttons)` for a fresh capture, both empty unless
    the capture is a Task and exactly one Task it may repeat is still open
    now. Re-checked here, after the write, because the model's snapshot
    is only as fresh as the message."""
    if item_kind != "Task":
        return "", ()
    still_open = _live_open(conn, (t for t in repeat_of if t != new_id))
    if len(still_open) != 1:
        return "", ()
    task_id = still_open[0]["id"]
    return (
        f" · #{task_id} is still open",
        ((f"That was #{task_id}: mark it done", f"dup:{new_id}:{task_id}"),),
    )
