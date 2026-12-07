"""What the agent reads to build or re-structure a Program (ticket 172 D4):
each live Program's Cards in ring order and their Slots, with no load (loads
are the progression fold's, LVTM-0033), its Coverage, the equipment
inventory, and an Exercise search. Read-only folds the app already computes.

Cardio (179 D5): each Card's cardio Slots at the range their next Session
opens at, never the stored seed, and the Program's planned and logged weekly
cardio minutes against the band.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from core.change_sets.program_coverage import format_sets
from core.training.cardio_coverage import get_cardio_band, logged_cardio_minutes, planned_cardio_minutes
from core.training.cardio_progression import next_cardio_prescription
from core.training.cardio_slots import live_cardio_slots_for_card
from core.training.coverage import audit_program
from core.training.coverage_logged import WINDOW_DAYS
from core.training.equipment import list_inventory
from core.training.exercise_availability import is_unavailable
from core.training.exercise_search import rank
from core.training.exercises import KINDS, get_exercise_or_raise, list_live_exercises, muscles_for
from core.training.programs import live_cards_for_program
from core.training.slots import live_slots_for_card

SEARCH_LIMIT = 20


def _slot(conn: sqlite3.Connection, slot: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": slot["id"], "exercise_id": slot["exercise_id"],
        "exercise": get_exercise_or_raise(conn, slot["exercise_id"])["name"],
        "target_sets": slot["target_sets"], "rep_lo": slot["rep_lo"], "rep_hi": slot["rep_hi"],
        "increment": slot["increment"],
    }


def _cardio_slot(conn: sqlite3.Connection, slot: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": slot["id"], "exercise_id": slot["exercise_id"],
        "exercise": get_exercise_or_raise(conn, slot["exercise_id"])["name"],
        **next_cardio_prescription(conn, slot), "increment": slot["increment"], "notes": slot["notes"],
    }


def _cardio(conn: sqlite3.Connection, program_id: int, today: date) -> dict[str, Any]:
    band = get_cardio_band()
    return {
        "planned_weekly_minutes": format_sets(planned_cardio_minutes(conn, program_id, today=today)),
        "logged_weekly_minutes": {
            window: format_sets(logged_cardio_minutes(conn, program_id, window=window, today=today))
            for window in WINDOW_DAYS
        },
        "band": {"lo": band["mev"], "hi": band["mav"]},
    }


def _program(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> dict[str, Any]:
    cards = [
        {"id": card["id"], "name": card["name"],
         "slots": [_slot(conn, slot) for slot in live_slots_for_card(conn, card["id"])],
         "cardio_slots": [_cardio_slot(conn, slot) for slot in live_cardio_slots_for_card(conn, card["id"])]}
        for card in live_cards_for_program(conn, row["id"])
    ]
    coverage = {
        muscle: {"weekly_sets": format_sets(figure["weekly_sets"]), "status": figure["status"]}
        for muscle, figure in sorted(audit_program(conn, row["id"], today=today).items())
    }
    return {"id": row["id"], "name": row["name"], "area_id": row["area_id"], "habit_id": row["habit_id"],
            "active": bool(row["active"]), "cards": cards, "coverage": coverage,
            "cardio": _cardio(conn, row["id"], today)}


def programs_view(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM program_live ORDER BY id").fetchall()
    return [_program(conn, row, today) for row in rows]


def equipment_view(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [{"equipment": row["equipment"], "available": bool(row["available"])} for row in list_inventory(conn)]


def search_exercises(conn: sqlite3.Connection, q: str, kind: str = "strength") -> list[dict[str, Any]]:
    """The best `SEARCH_LIMIT` live exercises of `kind` for `q`, by
    `exercise_search.rank`."""
    if kind not in KINDS:
        raise ValueError(f"kind {kind!r} is not one of {sorted(KINDS)}")
    return [
        {"id": row["id"], "name": row["name"], "equipment": row["equipment"],
         "primary_muscles": muscles_for(conn, row["id"])["primary"],
         "unavailable": is_unavailable(conn, row["id"])}
        for row in rank(list_live_exercises(conn, kind=kind), q)[:SEARCH_LIMIT]
    ]
