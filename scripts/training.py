#!/usr/bin/env python3
"""Open, log into and finish gym Sessions from the terminal, through the same
`core` primitives the web UI uses (ticket 142 D1). It exists so a verification
journey can build the past it needs: finished Sessions on earlier dates, with
the sets already lifted, because the running app only ever reads the wall clock.

    python scripts/training.py open
    python scripts/training.py open --date 2026-11-06
    python scripts/training.py log 1 "Goblet Squat" 12 120
    python scripts/training.py log 1 "Goblet Squat" 8 47.5 --rir 2
    python scripts/training.py finish 1 --date 2026-11-06

⚠️ **Preconditions only.** A journey seeds with this and then drives the action
under test through the UI. Never use it as the action being proved.

⚠️ `open` freezes the ring's next Card onto a Session dated `--date`, exactly
`POST /sessions` with a chosen date. The ring counts *finished* Sessions, so a
Session opened but never finished does not advance it. `--date` also dates
`finish`, whose repair hooks run as of that day.

⚠️ `load` is pounds as typed (`47.5`), scaled by `Unit.POUNDS` like the web
sheet's. `--rir` is the set's own effort: 0 failed, 1 = 0-1, 2 = 1-2, 3 = 3+ left.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import base_parser, run, today_from  # noqa: E402
from core.sources import Source  # noqa: E402
from core.training.exercises import get_exercise_or_raise  # noqa: E402
from core.training.programs import get_card_or_raise  # noqa: E402
from core.training.progression_rule import RIR_CODES  # noqa: E402
from core.training.session_log import log_set, session_detail  # noqa: E402
from core.training.sessions import finish_session, get_session_or_raise, open_session  # noqa: E402
from core.units import Unit  # noqa: E402


def cmd_open(conn, args) -> None:  # type: ignore[no-untyped-def]
    session_id = open_session(conn, args.program, today_from(args), source=Source.SCRIPT)
    session = get_session_or_raise(conn, session_id)
    card = get_card_or_raise(conn, session["card_id"])
    print(f"  Session #{session_id}  {card['name']}  on {session['occurred_on']}")


def cmd_log(conn, args) -> None:  # type: ignore[no-untyped-def]
    wanted = args.exercise.strip().lower()
    lines = session_detail(conn, args.session)["exercises"]
    named = [
        line["prescribed_set"]
        for line in lines
        if get_exercise_or_raise(conn, line["prescribed_set"]["exercise_id"])["name"].lower() == wanted
    ]
    if not named:
        have = ", ".join(
            get_exercise_or_raise(conn, line["prescribed_set"]["exercise_id"])["name"] for line in lines
        )
        raise ValueError(f"session {args.session} has no exercise named {args.exercise!r} -- it has: {have}")
    set_id = log_set(
        conn,
        args.session,
        named[0]["id"],
        args.reps,
        Unit.POUNDS.parse(args.load),
        source=Source.SCRIPT,
        rir=args.rir,
    )
    print(f"  logged set #{set_id}: {args.exercise} {args.reps} x {args.load} lb")


def cmd_finish(conn, args) -> None:  # type: ignore[no-untyped-def]
    finish_session(conn, args.session, today=today_from(args))
    print(f"  Session #{args.session} finished")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    opn = sub.add_parser("open", help="open the Program's next Card as a Session on --date")
    opn.add_argument("--program", type=int, default=1, help="Program id (default 1, the seeded one)")
    opn.set_defaults(func=cmd_open)

    log = sub.add_parser("log", help="log one set against an exercise of a Session")
    log.add_argument("session", type=int)
    log.add_argument("exercise", help="the exercise's name, as the Session shows it")
    log.add_argument("reps", type=int)
    log.add_argument("load", help="pounds, e.g. 47.5 (0 for bodyweight)")
    log.add_argument("--rir", type=int, default=None, choices=RIR_CODES)
    log.set_defaults(func=cmd_log)

    fin = sub.add_parser("finish", help="finish a Session, advancing the ring")
    fin.add_argument("session", type=int)
    fin.set_defaults(func=cmd_finish)

    run(parser)


if __name__ == "__main__":
    main()
