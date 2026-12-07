#!/usr/bin/env python3
"""Manage Habits from the terminal, through the same `core` primitives
the bot and web UI use -- `delete_habit`, `void_completion` and friends
have no HTTP route (see `scripts/_common.py`'s module docstring), so
this is their only surface besides a Python shell.

    python scripts/habits.py list
    python scripts/habits.py add "Gym" --area Fitness --weekdays mon,wed,fri
    python scripts/habits.py add "Read" --area Personal --per-week 3
    python scripts/habits.py rename 4 "Morning Gym"
    python scripts/habits.py refile 4 --area Personal
    python scripts/habits.py schedule 4 --weekdays mon,wed,fri,sat
    python scripts/habits.py schedule 4 --per-week 4 --correct
    python scripts/habits.py rm 4
    python scripts/habits.py done 4
    python scripts/habits.py done 4 --on 2026-09-01
    python scripts/habits.py undo 4 --on 2026-09-01

⚠️ **A Habit's `schedule_kind` (weekday-set vs. n-per-week) is
permanent** (LVTM-0024) -- switching between the two counts different
periods, so a streak spanning both is not a number. There is no flag
for it here; retire the Habit with `rm` and `add` a new one instead.

⚠️ **`schedule` defaults to a Supersede** -- it appends a new version
that lands at the next legal boundary (the next day for a weekday set,
the next anchored week for a target count) and leaves every past
period's verdict untouched (LVTM-0025). **`--correct` is a different
act**: it edits the version currently in force *in place*, asserting
the recorded schedule was never true -- history re-folds and
`best_streak` may fall. Nothing here infers one from the size of the
change; you say which you mean.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import (  # noqa: E402
    add_yes_flag,
    resolve_area,
    base_parser,
    confirm,
    print_rows,
    run,
    today_from,
)
from core.habit_log import (  # noqa: E402
    best_streak,
    current_streak,
    log_completion,
    void_completion,
)
from core.habits import (  # noqa: E402
    ScheduleKind,
    create_habit,
    delete_habit,
    get_live_habit_or_raise,
    parse_weekdays,
    schedule_versions_for,
    supersede_schedule,
)
from core.habits import correct_schedule as _correct_schedule  # noqa: E402
from core.habits_edit import edit_habit  # noqa: E402
from core.sources import Source
from core.versions import resolve_as_of  # noqa: E402

_WEEKDAY_NAMES = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _parse_weekday_list(text: str) -> list[int]:
    names = [w.strip().lower() for w in text.split(",") if w.strip()]
    try:
        return [_WEEKDAY_NAMES.index(n) for n in names]
    except ValueError as exc:
        raise ValueError(
            f"unrecognized weekday in {text!r} -- use a comma-separated list "
            "of mon,tue,wed,thu,fri,sat,sun"
        ) from exc


def _format_weekdays(weekdays_text: str) -> str:
    return ",".join(_WEEKDAY_NAMES[i] for i in sorted(parse_weekdays(weekdays_text)))


def _schedule_label(version) -> str:  # type: ignore[no-untyped-def]
    if ScheduleKind(version["schedule_kind"]) is ScheduleKind.WEEKDAY_SET:
        return _format_weekdays(version["weekdays"])
    return f"{version['n_per_week']}x/week"


def cmd_list(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    rows = conn.execute(
        "SELECT h.id, h.name, a.label AS area FROM habit_live h "
        "JOIN area a ON a.id = h.area_id ORDER BY h.id"
    ).fetchall()
    out = []
    for r in rows:
        versions = schedule_versions_for(conn, r["id"])
        try:
            current = resolve_as_of(versions, today)
        except ValueError:
            # Created with a future start date -- not due yet, mirroring
            # `core.allowances.has_started_by`'s "not started" state.
            # `resolve_as_of` raises rather than returning anything to
            # fold a streak against, so this is not an error to surface.
            first = versions[0]
            out.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "area": r["area"],
                    "schedule": f"{_schedule_label(first)} (starts {first['effective_from']})",
                    "streak": 0,
                    "best": 0,
                }
            )
            continue
        out.append(
            {
                "id": r["id"],
                "name": r["name"],
                "area": r["area"],
                "schedule": _schedule_label(current),
                "streak": current_streak(conn, r["id"], today),
                "best": best_streak(conn, r["id"], today),
            }
        )
    print_rows(
        out,
        [
            ("id", "id"),
            ("name", "name"),
            ("area", "area"),
            ("schedule", "schedule"),
            ("streak", "streak"),
            ("best", "best"),
        ],
    )


def cmd_add(conn, args) -> None:  # type: ignore[no-untyped-def]
    area_id = resolve_area(conn, args.area)
    # ⚠️ `--from` matters more than it looks. A Habit whose schedule starts
    # today is due today, so adding a daily Habit on a Sunday evening
    # books a miss for that Sunday before you have even seen it. Matching
    # `allowances.py add --from`, which exists for the same reason.
    start = date.fromisoformat(args.start) if args.start else today_from(args)
    if args.weekdays:
        weekdays = _parse_weekday_list(args.weekdays)
        habit_id = create_habit(
            conn, area_id, args.name, ScheduleKind.WEEKDAY_SET, start, weekdays=weekdays
        )
        sched_desc = ",".join(_WEEKDAY_NAMES[w] for w in sorted(weekdays))
    else:
        habit_id = create_habit(
            conn, area_id, args.name, ScheduleKind.N_PER_WEEK, start, n_per_week=args.per_week
        )
        sched_desc = f"{args.per_week}x/week"
    print(f"  added #{habit_id}  {args.name} ({args.area}, {sched_desc}) starting {start}")


def cmd_rename(conn, args) -> None:  # type: ignore[no-untyped-def]
    before = get_live_habit_or_raise(conn, args.id)
    edit_habit(conn, args.id, name=args.new_name)
    print(f"  #{args.id}: {before['name']!r} -> {args.new_name!r}")


def cmd_refile(conn, args) -> None:  # type: ignore[no-untyped-def]
    before = get_live_habit_or_raise(conn, args.id)
    area_id = resolve_area(conn, args.area)
    edit_habit(conn, args.id, area_id=area_id)
    print(f"  #{args.id} {before['name']}: refiled to {args.area}")


def cmd_schedule(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    weekdays = _parse_weekday_list(args.weekdays) if args.weekdays else None
    n_per_week = args.per_week

    if args.correct:
        versions = schedule_versions_for(conn, args.id)
        current = resolve_as_of(versions, today)
        _correct_schedule(
            conn, args.id, current["id"], today, weekdays=weekdays, n_per_week=n_per_week
        )
        print(
            f"  #{args.id}: corrected version {current['id']} "
            f"(effective {current['effective_from']}) in place -- history re-folded"
        )
    else:
        supersede_schedule(conn, args.id, today, weekdays=weekdays, n_per_week=n_per_week)
        new_version = schedule_versions_for(conn, args.id)[-1]
        print(
            f"  #{args.id}: superseded -- new version effective "
            f"{new_version['effective_from']} (past periods unaffected)"
        )


def cmd_rm(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_live_habit_or_raise(conn, args.id)
    if not confirm(
        f"retire Habit #{args.id} {row['name']}? it stops counting toward streaks",
        assume_yes=args.yes,
    ):
        print("  cancelled")
        return
    delete_habit(conn, args.id)
    print(f"  retired #{args.id} {row['name']} (soft-deleted -- the row is still there)")


def cmd_done(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    completed_on = date.fromisoformat(args.on) if args.on else today
    completion_id = log_completion(conn, args.id, completed_on, today, source=Source.SCRIPT)
    note = "" if completed_on == today else " (backfilled)"
    print(f"  #{args.id}: completion #{completion_id} logged for {completed_on}{note}")


def cmd_undo(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    completed_on = date.fromisoformat(args.on)
    void_completion(conn, args.id, completed_on, today)
    print(f"  #{args.id}: completion on {completed_on} voided")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show every live Habit").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="create a Habit")
    add.add_argument("name")
    add.add_argument("--area", required=True, metavar="LABEL")
    sched = add.add_mutually_exclusive_group(required=True)
    sched.add_argument("--weekdays", metavar="mon,wed,fri")
    sched.add_argument("--per-week", type=int, metavar="N")
    add.add_argument(
        "--from", dest="start", metavar="YYYY-MM-DD",
        help="first day the schedule is in force (default: today)",
    )
    add.set_defaults(func=cmd_add)

    rename = sub.add_parser("rename", help="rename a Habit")
    rename.add_argument("id", type=int)
    rename.add_argument("new_name")
    rename.set_defaults(func=cmd_rename)

    refile = sub.add_parser("refile", help="move a Habit to a different Area")
    refile.add_argument("id", type=int)
    refile.add_argument("--area", required=True, metavar="LABEL")
    refile.set_defaults(func=cmd_refile)

    schedule = sub.add_parser(
        "schedule",
        help="change a Habit's schedule (Supersede by default, --correct to edit in place)",
        epilog="schedule_kind (weekday_set <-> n_per_week) is permanent -- "
        "archive and create a new Habit instead.",
    )
    schedule.add_argument("id", type=int)
    sched2 = schedule.add_mutually_exclusive_group(required=True)
    sched2.add_argument("--weekdays", metavar="mon,wed,fri")
    sched2.add_argument("--per-week", type=int, metavar="N")
    schedule.add_argument(
        "--correct",
        action="store_true",
        help="edit the version currently in force in place, instead of "
        "appending a new one at the next boundary",
    )
    schedule.set_defaults(func=cmd_schedule)

    rm = sub.add_parser("rm", help="retire a Habit (soft-delete)")
    rm.add_argument("id", type=int)
    add_yes_flag(rm)
    rm.set_defaults(func=cmd_rm)

    done = sub.add_parser("done", help="log a Completion")
    done.add_argument("id", type=int)
    done.add_argument("--on", metavar="YYYY-MM-DD", help="default: today")
    done.set_defaults(func=cmd_done)

    undo = sub.add_parser("undo", help="void a mis-logged Completion")
    undo.add_argument("id", type=int)
    undo.add_argument("--on", required=True, metavar="YYYY-MM-DD")
    undo.set_defaults(func=cmd_undo)

    run(parser)


if __name__ == "__main__":
    main()
