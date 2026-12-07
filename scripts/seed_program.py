#!/usr/bin/env python3
"""Seed the one starting Program -- "Full Body A/B/C" -- from the terminal
(ticket 112a). Deterministic, no LLM, no network; see
`core/training/program_seed.py` for the template itself and the full tuning rationale.

    python scripts/seed_program.py
    python scripts/seed_program.py --date 2026-10-01

⚠️ **Idempotent.** Re-running this prints the existing Program's id and
writes nothing -- it is looked up by (Area, Habit, name) before anything
is created. Safe to put in a provisioning script that runs on every
deploy.

⚠️ **Fails loudly on a bad slug.** Every exercise slug in the template is
resolved against the live Exercise library before any Program/Card/Slot
row is written -- a typo'd or deleted slug raises instead of silently
dropping that Slot, which is the exact failure this ticket exists to
prevent (a muscle that quietly never gets trained).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from _common import base_parser, run, today_from  # noqa: E402
from core.training.program_seed import seed_full_body_program  # noqa: E402
from core.training.programs import live_cards_for_program  # noqa: E402
from core.training.slots import live_slots_for_card  # noqa: E402


def cmd_seed(conn, args) -> None:  # type: ignore[no-untyped-def]
    today = today_from(args)
    program_id = seed_full_body_program(conn, today=today)
    cards = live_cards_for_program(conn, program_id)
    total_slots = sum(len(live_slots_for_card(conn, c["id"])) for c in cards)
    print(f"  Program #{program_id} \"Full Body\" -- {len(cards)} Cards, {total_slots} Slots")
    for card in cards:
        n = len(live_slots_for_card(conn, card["id"]))
        print(f"    {card['name']}: {n} Slots")


def main() -> None:
    parser = base_parser(__doc__.split("\n")[0])
    parser.set_defaults(func=cmd_seed)
    run(parser)


if __name__ == "__main__":
    main()
