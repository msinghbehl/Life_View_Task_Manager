#!/usr/bin/env python3
"""Propose a Change set, or answer an approval request, from the terminal
(ticket 167), through the same `core.change_sets` functions the agent and
the bot use.

    python scripts/change_sets.py propose '{"summary": "...", "lines": [
        {"kind": "task_create", "payload": {"area_id": 5, "body": "Book test"},
         "reason": "you said so", "reason_source": "chat"}]}'
    python scripts/change_sets.py answer 3 approve     # or: discard

`propose` stands in for the MCP agent until slice 3 ships it. `answer` is
what the bot's ✅ calls; it exists so a journey can approve on a scratch
database, where no bot runs.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import base_parser, run, today_from  # noqa: E402
from core.change_sets.requests import ACTIONS, answer_request  # noqa: E402
from core.change_sets.store import ChangeSetRefused, ProposedLine, propose_change_set  # noqa: E402


def cmd_propose(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    spec = json.loads(args.json)
    lines = [
        ProposedLine(line["kind"], line["payload"], line["reason"], line["reason_source"],
                     line.get("reason_fact_id"))
        for line in spec["lines"]
    ]
    try:
        set_id = propose_change_set(conn, spec["summary"], lines, today_from(args))
    except ChangeSetRefused as exc:
        raise ValueError(str(exc)) from exc
    print(f"  proposed Change set #{set_id}")


def cmd_answer(conn: sqlite3.Connection, args: argparse.Namespace) -> None:
    print(f"  {answer_request(conn, args.request_id, args.action, today_from(args))}")


def main() -> None:
    parser = base_parser("Propose a Change set or answer an approval request.")
    sub = parser.add_subparsers(dest="command", required=True)

    propose = sub.add_parser("propose", help="store a pending Change set from JSON")
    propose.add_argument("json", help='{"summary": ..., "lines": [{kind, payload, reason, reason_source, reason_fact_id?}]}')
    propose.set_defaults(func=cmd_propose)

    answer = sub.add_parser("answer", help="approve or discard through an approval request")
    answer.add_argument("request_id", type=int)
    answer.add_argument("action", choices=ACTIONS)
    answer.set_defaults(func=cmd_answer)

    run(parser)


if __name__ == "__main__":
    main()
