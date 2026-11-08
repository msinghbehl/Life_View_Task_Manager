"""The two stateless Task buttons ticket 74 adds (D3, D4).

- `taskdone:<id>`: one of the choices asked when a "done" fits two or
  more open Tasks. The tap is the confirmation, as a Reminder's
  `[✅ Done]` is, because the button names the Task in full.
- `dup:<new_id>:<task_id>`: "That was #7" on a capture that repeats an
  open Task. Completes #7 and soft-deletes the new capture.

⚠️ Both are answered from the database alone, never from
`bot_transport.state.PENDING`, so a restart cannot expire them. That is
why each re-checks every row it names before writing: the button may be
tapped days later, after the Task was finished somewhere else.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.execute_actions import confirm_action
from bot_ops.humanize_refusal import humanize_refusal
from bot_ops.ids import EntityRef, EntityTable
from bot_ops.open_tasks import load_open_tasks
from bot_ops.operations import ActionOperation, ActionVerb
from core.items import complete_task, delete_item

_MALFORMED = "⚠️ That button is malformed, so nothing changed."


def answer_task_button(conn: sqlite3.Connection, data: str, today: date) -> str | None:
    """The reply to a Task button, or `None` when `data` is not one."""
    namespace, _, rest = data.partition(":")
    if namespace == "taskdone":
        return _task_done(conn, rest, today)
    if namespace == "dup":
        return _repeat(conn, rest, today)
    return None


def _task_done(conn: sqlite3.Connection, raw_id: str, today: date) -> str:
    if not raw_id.isdigit():
        return _MALFORMED
    op = ActionOperation(ActionVerb.DONE, EntityRef(EntityTable.ITEM, int(raw_id)))
    try:
        return confirm_action(conn, op, today).text
    except ValueError as exc:
        return f"⚠️ {humanize_refusal(conn, str(exc))}"


def _repeat(conn: sqlite3.Connection, rest: str, today: date) -> str:
    new_raw, _, task_raw = rest.partition(":")
    if not (new_raw.isdigit() and task_raw.isdigit()):
        return _MALFORMED
    new_id, task_id = int(new_raw), int(task_raw)
    open_tasks = {t["id"]: t for t in load_open_tasks(conn)}
    if task_id not in open_tasks:
        return f"⚠️ #{task_id} is no longer open, so nothing changed."
    if new_id not in open_tasks:
        return f"⚠️ #{new_id} has already been changed, so nothing changed."
    complete_task(conn, task_id, completed_on=today)
    delete_item(conn, new_id)
    return f'✅ Done: #{task_id} "{open_tasks[task_id]["body"]}" · removed #{new_id} as a repeat'
