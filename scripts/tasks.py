#!/usr/bin/env python3
"""Manage captured Tasks from the terminal, through the same `core`
primitives the bot and web UI use -- `delete_item` and a Correction to a
Task's due date have no HTTP route (see `scripts/_common.py`'s module
docstring), so this is their only surface besides a Python shell.

    python scripts/tasks.py list
    python scripts/tasks.py list --area Fitness --status open
    python scripts/tasks.py add "Renew passport" --area Admin
    python scripts/tasks.py add "Pay rent" --area Finance --due 2026-09-10
    python scripts/tasks.py add "Someday: learn Spanish" --area Personal --kind loop
    python scripts/tasks.py edit 4 --body "Renew passport (expedited)"
    python scripts/tasks.py due 4 --to 2026-09-15
    python scripts/tasks.py due 4 --to 2026-09-01 --correct
    python scripts/tasks.py done 4
    python scripts/tasks.py rm 4

⚠️ **`due`'s target date is `--to`, never `--date`** -- this tool's own
`--date` (from `scripts/_common.py`'s `base_parser`) already means
"treat this as today" and shares one `argparse` namespace slot with every
other flag of the same name; naming `due`'s new value `--date` too would
silently let whichever one is parsed last overwrite the other, shifting
the Supersede boundary by however far apart the two dates are with no
error at all. `--to`/`--on` (below) are this script's answer, matching
`goals.py extend --to` and `habits.py done --on`.

⚠️ **`due` defaults to a Supersede** -- it appends a new due-date Version
that lands at the next day boundary, so an already-CLOSED day's Forgone
XP and heatmap Mark are left untouched (LVTM-0024/LVTM-0025).
**`--correct` is a different act**: it edits the Version currently in
force *in place*, asserting the recorded due date was never true --
history may re-fold and a CLOSED day's verdict may change. Nothing here
infers one from the size of the change; you say which you mean.

⚠️ **`--kind loop` creates an ordinary Task, deliberately left dateless**
-- an Open Loop (CONTEXT.md) is not a stored kind, it is any dateless
Open Task, so `--kind loop` simply refuses a `--due` in the same call
rather than writing a different row shape. `Idea`/`Note` capture has no
terminal tool here; this script is Tasks only.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import (  # noqa: E402
    add_yes_flag,
    base_parser,
    confirm,
    print_rows,
    resolve_area,
    run,
    today_from,
)
from core.items import (  # noqa: E402
    Kind,
    complete_task,
    create_item,
    delete_item,
    get_item_or_raise,
    set_due_date,
)
from core.items_edit import edit_item  # noqa: E402
from core.sources import Source
from core.task_due_dates import correct_due_date, due_date_versions_for  # noqa: E402
from core.versions import resolve_as_of  # noqa: E402


def cmd_list(conn, args) -> None:  # type: ignore[no-untyped-def]
    query = (
        "SELECT i.id, i.body, i.due_date, i.status, a.label AS area "
        "FROM item_live i JOIN area a ON a.id = i.area_id "
        "WHERE i.kind = 'Task'"
    )
    params: list[object] = []
    if args.area:
        area_id = resolve_area(conn, args.area)
        query += " AND i.area_id = ?"
        params.append(area_id)
    if args.status:
        query += " AND i.status = ?"
        params.append("Open" if args.status == "open" else "Done")
    query += " ORDER BY i.id"
    rows = conn.execute(query, params).fetchall()
    print_rows(
        [
            {
                "id": r["id"],
                "body": r["body"],
                "area": r["area"],
                "status": r["status"],
                "due": r["due_date"] or "-",
            }
            for r in rows
        ],
        [("id", "id"), ("body", "body"), ("area", "area"), ("status", "status"), ("due", "due")],
    )


def cmd_add(conn, args) -> None:  # type: ignore[no-untyped-def]
    if args.kind == "loop" and args.due:
        raise ValueError(
            "--kind loop is dateless by definition (an Open Loop) -- "
            "use --kind task with --due instead"
        )
    area_id = resolve_area(conn, args.area)
    due_date = date.fromisoformat(args.due) if args.due else None
    item_id = create_item(conn, Kind.TASK, args.body, area_id, due_date, source=Source.SCRIPT)
    due_note = f", due {args.due}" if args.due else ""
    print(f"  added #{item_id}  {args.body} ({args.area}{due_note})")


def cmd_edit(conn, args) -> None:  # type: ignore[no-untyped-def]
    get_item_or_raise(conn, args.id)
    area_id = resolve_area(conn, args.area) if args.area else None
    edit_item(conn, args.id, body=args.body, area_id=area_id)
    after = get_item_or_raise(conn, args.id)
    print(f"  #{args.id}: {after['body']}")


def cmd_due(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    new_due = args.to
    if args.correct:
        versions = due_date_versions_for(conn, args.id)
        if not versions:
            raise ValueError(
                f"item {args.id} has never had a due date -- there is "
                "nothing to correct; run `due` without --correct to set one"
            )
        current = resolve_as_of(versions, today)
        correct_due_date(conn, args.id, current["id"], new_due, today)
        print(
            f"  #{args.id}: corrected version {current['id']} "
            f"(effective {current['effective_from']}) to {new_due} in place -- "
            "history re-folded"
        )
    else:
        set_due_date(conn, args.id, new_due, today)
        print(f"  #{args.id}: superseded -- due {new_due} from the next day boundary onward")


def cmd_done(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    completed_on = date.fromisoformat(args.on) if args.on else today
    complete_task(conn, args.id, completed_on=completed_on)
    row = get_item_or_raise(conn, args.id)
    print(f"  #{args.id}: {row['body']} -- Done ({row['completed_on']})")


def cmd_rm(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_item_or_raise(conn, args.id)
    if not confirm(f"delete Item #{args.id} {row['body']!r}?", assume_yes=args.yes):
        print("  cancelled")
        return
    delete_item(conn, args.id)
    print(f"  deleted #{args.id} (soft-deleted -- the row is still there)")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    lst = sub.add_parser("list", help="show live Tasks")
    lst.add_argument("--area", metavar="LABEL")
    lst.add_argument("--status", choices=["open", "done"])
    lst.set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="capture a Task")
    add.add_argument("body")
    add.add_argument("--area", required=True, metavar="LABEL")
    add.add_argument("--due", metavar="YYYY-MM-DD")
    add.add_argument(
        "--kind", choices=["task", "loop"], default="task",
        help="'loop' is a dateless Task (an Open Loop) and refuses --due",
    )
    add.set_defaults(func=cmd_add)

    edit = sub.add_parser("edit", help="edit a Task's body/area")
    edit.add_argument("id", type=int)
    edit.add_argument("--body")
    edit.add_argument("--area", metavar="LABEL")
    edit.set_defaults(func=cmd_edit)

    due = sub.add_parser(
        "due",
        help="set/move a Task's due date (Supersede by default, --correct to edit in place)",
    )
    due.add_argument("id", type=int)
    due.add_argument("--to", required=True, metavar="YYYY-MM-DD")
    due.add_argument(
        "--correct", action="store_true",
        help="edit the due-date Version currently in force in place, "
        "instead of appending a new one at the next day boundary",
    )
    due.set_defaults(func=cmd_due)

    done = sub.add_parser("done", help="complete a Task")
    done.add_argument("id", type=int)
    done.add_argument("--on", metavar="YYYY-MM-DD", help="default: today")
    done.set_defaults(func=cmd_done)

    rm = sub.add_parser("rm", help="delete a Task (soft-delete)")
    rm.add_argument("id", type=int)
    add_yes_flag(rm)
    rm.set_defaults(func=cmd_rm)

    run(parser)


if __name__ == "__main__":
    main()
