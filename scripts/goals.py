#!/usr/bin/env python3
"""Manage Goals from the terminal, through the same `core` primitives the
bot and web UI use -- `delete_goal`, `mark_achieved`/`mark_missed`,
`extend_goal` and `void_reading` have no HTTP route (see
`scripts/_common.py`'s module docstring), so this is their only surface
besides a Python shell.

    python scripts/goals.py list
    python scripts/goals.py add "Read 12 books" --area Personal --open-ended
    python scripts/goals.py add "Lose weight" --area Fitness --dated \
        --target-date 2026-12-31 --unit POUNDS --measure level \
        --start 180.0 --target 165.0
    python scripts/goals.py edit 4 --name "Pay off Visa"
    python scripts/goals.py extend 4 --to 2027-01-31 --reason "moved house"
    python scripts/goals.py achieve 4   # or: miss 4, void-reading 12
    python scripts/goals.py reading 5 --value 205.4 [--on 2026-09-01]
    python scripts/goals.py rm 4

⚠️ **`extend` is a punishment, not a free edit.** A plain field edit of
`target_date` is refused on purpose -- LVTM-0025 names Extend as the one
legal way to move a Dated Goal's deadline, and it always costs a written
`--reason` plus a tick of the Goal's permanent slip count, capped at 3
lifetime extensions (the 4th call is refused; only `achieve`/`miss`
remain after that). Overdue itself never costs XP (LVTM-0014) -- the
slip count and this cap are the entire punishment.

⚠️ **`--start`/`--target`/`--value` are human decimals in the Goal's own
unit**, converted through `Unit.parse` (LVTM-0007) -- never an
already-scaled integer. A Measured Goal's four measure fields are fixed
at creation and all-or-nothing: `edit` retunes `--start`/`--target`, but
never adds a measure to a Goal created without one.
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
from core.goal_extensions import MAX_EXTENSIONS, extend_goal, slip_count  # noqa: E402
from core.goal_readings import add_reading, current_value, progress, void_reading  # noqa: E402
from core.goals import (  # noqa: E402
    GoalKind,
    MeasureKind,
    create_goal,
    delete_goal,
    get_live_goal_or_raise,
    goal_status,
    mark_achieved,
    mark_missed,
)
from core.goals_edit import edit_goal  # noqa: E402
from core.sources import Source
from core.units import Unit  # noqa: E402


def _measure_label(conn, goal, today: date) -> str:  # type: ignore[no-untyped-def]
    """`-` for a qualitative Goal; otherwise `current/target UNIT (pct%)`,
    folded fresh on every call (LVTM-0006/LVTM-0011) -- never cached on
    the row, since `progress` re-reads `goal_reading` each time."""
    if goal["measure_kind"] is None:
        return "-"
    unit = Unit(goal["unit"])
    current = current_value(conn, goal["id"], today=today)
    pct = float(progress(conn, goal["id"], today=today)) * 100
    return (
        f"{unit.format(current)}/{unit.format(int(goal['target_value']))} "
        f"{unit.value} ({pct:.0f}%)"
    )


def cmd_list(conn, args) -> None:  # type: ignore[no-untyped-def]
    rows = conn.execute(
        "SELECT g.*, a.label AS area_label FROM goal_live g "
        "JOIN area a ON a.id = g.area_id ORDER BY g.id"
    ).fetchall()
    out = []
    for r in rows:
        kind = GoalKind(r["kind"])
        target = r["target_date"] if kind is GoalKind.DATED else f"review every {r['review_cadence_days']}d"
        out.append(
            {
                "id": r["id"],
                "name": r["name"],
                "area": r["area_label"],
                "kind": kind.value,
                "target": target,
                "status": goal_status(conn, r["id"]).value,
                "progress": _measure_label(conn, r, today_from(args)),
            }
        )
    print_rows(
        out,
        [
            ("id", "id"),
            ("name", "name"),
            ("area", "area"),
            ("kind", "kind"),
            ("target", "target"),
            ("status", "status"),
            ("progress", "progress"),
        ],
    )


def cmd_add(conn, args) -> None:  # type: ignore[no-untyped-def]
    area_id = resolve_area(conn, args.area)

    if args.dated:
        if not args.target_date:
            raise ValueError("--dated requires --target-date YYYY-MM-DD")
        if args.cadence is not None:
            raise ValueError("--cadence only applies to --open-ended")
        kind = GoalKind.DATED
        target_date = date.fromisoformat(args.target_date)
        cadence = None
    else:
        if args.target_date:
            raise ValueError("--open-ended must not be given --target-date")
        kind = GoalKind.OPEN_ENDED
        target_date = None
        cadence = args.cadence

    measure_fields = (args.unit, args.measure, args.start, args.target)
    unit = measure_kind = start_value = target_value = None
    if any(f is not None for f in measure_fields):
        if any(f is None for f in measure_fields):
            raise ValueError(
                "--unit, --measure, --start and --target are all-or-nothing "
                "for a Measured Goal"
            )
        try:
            unit = Unit[args.unit.upper()]
        except KeyError as exc:
            raise ValueError(
                f"{args.unit!r} is not a unit -- one of {[u.name for u in Unit]}"
            ) from exc
        measure_kind = MeasureKind(args.measure)
        start_value = unit.parse(args.start)
        target_value = unit.parse(args.target)

    goal_id = create_goal(
        conn, area_id, args.name, kind,
        target_date=target_date, review_cadence_days=cadence,
        unit=unit, measure_kind=measure_kind,
        start_value=start_value, target_value=target_value,
    )
    print(f"  added #{goal_id}  {args.name} ({args.area}, {kind.value})")


def cmd_edit(conn, args) -> None:  # type: ignore[no-untyped-def]
    goal = get_live_goal_or_raise(conn, args.id)
    area_id = resolve_area(conn, args.area) if args.area else None

    start_value = target_value = None
    if args.start is not None or args.target is not None:
        if goal["unit"] is None:
            raise ValueError(
                f"goal {args.id} has no measure -- --start/--target only "
                "apply to a Measured Goal, and a measure cannot be added "
                "after creation"
            )
        unit = Unit(goal["unit"])
        start_value = unit.parse(args.start) if args.start is not None else None
        target_value = unit.parse(args.target) if args.target is not None else None

    edit_goal(
        conn, args.id, name=args.name, area_id=area_id,
        start_value=start_value, target_value=target_value,
        review_cadence_days=args.cadence,
    )
    after = get_live_goal_or_raise(conn, args.id)
    print(f"  #{args.id}: {after['name']}")


def cmd_extend(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    new_target = date.fromisoformat(args.to)
    extend_goal(conn, args.id, new_target, args.reason, today)
    used = slip_count(conn, args.id)
    print(
        f"  #{args.id}: extended to {args.to} -- extension {used}/{MAX_EXTENSIONS} used"
        + (" (this was the last one)" if used >= MAX_EXTENSIONS else "")
    )


def cmd_achieve(conn, args) -> None:  # type: ignore[no-untyped-def]
    mark_achieved(conn, args.id, today_from(args))
    print(f"  #{args.id}: marked Achieved")


def cmd_miss(conn, args) -> None:  # type: ignore[no-untyped-def]
    mark_missed(conn, args.id, today_from(args))
    print(f"  #{args.id}: marked Missed")


def cmd_reading(conn, args) -> None:  # type: ignore[no-untyped-def]
    goal = get_live_goal_or_raise(conn, args.id)
    if goal["unit"] is None:
        raise ValueError(f"goal {args.id} is not measured -- it cannot log a Reading")
    unit = Unit(goal["unit"])
    amount = unit.parse(args.value)
    today = today_from(args)
    occurred_on = date.fromisoformat(args.on) if args.on else today
    reading_id = add_reading(conn, args.id, amount, occurred_on, today, source=Source.SCRIPT)
    print(f"  #{args.id}: reading #{reading_id} logged for {occurred_on} ({args.value} {unit.value})")


def cmd_void_reading(conn, args) -> None:  # type: ignore[no-untyped-def]
    void_reading(conn, args.id)
    print(f"  reading #{args.id}: voided")


def cmd_rm(conn, args) -> None:  # type: ignore[no-untyped-def]
    row = get_live_goal_or_raise(conn, args.id)
    if not confirm(f"delete Goal #{args.id} {row['name']}?", assume_yes=args.yes):
        print("  cancelled")
        return
    delete_goal(conn, args.id)
    print(f"  deleted #{args.id} {row['name']} (soft-deleted -- the row is still there)")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show every live Goal").set_defaults(func=cmd_list)

    add = sub.add_parser("add", help="create a Goal")
    add.add_argument("name")
    add.add_argument("--area", required=True, metavar="LABEL")
    kind_group = add.add_mutually_exclusive_group(required=True)
    kind_group.add_argument("--dated", action="store_true", help="drives a countdown off --target-date")
    kind_group.add_argument("--open-ended", action="store_true", help="carries a review cadence instead")
    add.add_argument("--target-date", metavar="YYYY-MM-DD", help="required with --dated")
    add.add_argument("--cadence", type=int, metavar="DAYS", help="review cadence; --open-ended only, default 30")
    add.add_argument("--unit", metavar="POUNDS", help="Measured Goal: one of Unit's names")
    add.add_argument("--measure", choices=["level", "sum"], help="Measured Goal: level=replaces, sum=adds up")
    add.add_argument("--start", metavar="180.0", help="Measured Goal: starting value, in --unit")
    add.add_argument("--target", metavar="190.0", help="Measured Goal: target value, in --unit")
    add.set_defaults(func=cmd_add)

    edit = sub.add_parser("edit", help="edit a Goal's plain fields")
    edit.add_argument("id", type=int)
    edit.add_argument("--name")
    edit.add_argument("--area", metavar="LABEL")
    edit.add_argument("--start", metavar="180.0", help="Measured Goal only, in its own unit")
    edit.add_argument("--target", metavar="190.0", help="Measured Goal only, in its own unit")
    edit.add_argument("--cadence", type=int, metavar="DAYS")
    edit.set_defaults(func=cmd_edit)

    extend = sub.add_parser(
        "extend",
        help="push out a Dated Goal's target_date -- a punishment, not a free edit",
        epilog=f"costs a mandatory --reason and a permanent slip-count tick, "
        f"capped at {MAX_EXTENSIONS} lifetime extensions.",
    )
    extend.add_argument("id", type=int)
    extend.add_argument("--to", required=True, metavar="YYYY-MM-DD")
    extend.add_argument("--reason", required=True, help="mandatory -- Extend always costs a written reason")
    extend.set_defaults(func=cmd_extend)

    achieve = sub.add_parser("achieve", help="mark a Goal Achieved (explicit-only, never automatic)")
    achieve.add_argument("id", type=int)
    achieve.set_defaults(func=cmd_achieve)

    miss = sub.add_parser("miss", help="mark a Goal Missed (explicit-only, never automatic)")
    miss.add_argument("id", type=int)
    miss.set_defaults(func=cmd_miss)

    reading = sub.add_parser("reading", help="log a Reading against a Measured Goal")
    reading.add_argument("id", type=int)
    reading.add_argument("--value", required=True, metavar="205.4", help="in the Goal's own unit")
    reading.add_argument("--on", metavar="YYYY-MM-DD", help="default: today")
    reading.set_defaults(func=cmd_reading)

    void_reading_p = sub.add_parser("void-reading", help="void a mis-typed Reading")
    void_reading_p.add_argument("id", type=int, metavar="READING_ID")
    void_reading_p.set_defaults(func=cmd_void_reading)

    rm = sub.add_parser("rm", help="delete a Goal (soft-delete)")
    rm.add_argument("id", type=int)
    add_yes_flag(rm)
    rm.set_defaults(func=cmd_rm)

    run(parser)


if __name__ == "__main__":
    main()
