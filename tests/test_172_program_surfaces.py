"""Ticket 172 D4: the agent reads each live Program (Cards in ring order,
Slots without a load, Coverage) and the equipment inventory, searches the
Exercise library, and its sixth tool, a search, approves nothing."""
from __future__ import annotations

import json
from datetime import date

from core.training.exercise_availability import mark_unavailable
from core.training.programs import create_card, create_program, delete_program, reorder_cards
from core.training.slots import create_slot
from mcp_server.tools import Tools
from tests.test_172_program_lines import exercise

TODAY = date(2026, 12, 6)
FITNESS = 1


def test_context_carries_each_live_program_without_a_load(client_factory, conn):
    bench = exercise(conn, "Bench Press", primary=("chest",), secondary=("triceps",))
    squat = exercise(conn, "Barbell Squat", "barbell", primary=("quadriceps",))
    program = create_program(conn, FITNESS, "Gym", today=date(2026, 11, 1))
    push = create_card(conn, program, "Push day")
    legs = create_card(conn, program, "Leg day")
    reorder_cards(conn, program, [legs, push])
    create_slot(conn, push, bench, 4, 8, 12, 1350, increment=50)
    create_slot(conn, legs, squat, 3, 5, 8, 2250)
    delete_program(conn, create_program(conn, FITNESS, "Old", today=date(2026, 1, 1)))

    context = client_factory(TODAY).get("/change-sets/context").json()
    assert [p["name"] for p in context["programs"]] == ["Gym"]
    gym = context["programs"][0]
    assert [card["name"] for card in gym["cards"]] == ["Leg day", "Push day"]
    assert gym["cards"][1]["slots"] == [{
        "id": gym["cards"][1]["slots"][0]["id"], "exercise_id": bench, "exercise": "Bench Press",
        "target_sets": 4, "rep_lo": 8, "rep_hi": 12, "increment": 50,
    }]
    assert gym["coverage"]["chest"] == {"weekly_sets": "4", "status": "below_mev"}
    assert gym["coverage"]["triceps"] == {"weekly_sets": "2", "status": "below_mev"}
    assert "load" not in json.dumps(context["programs"])
    equipment = {row["equipment"]: row["available"] for row in context["equipment"]}
    assert equipment["barbell"] is False and equipment["dumbbell"] is True


def test_exercise_search_route(client_factory, conn):
    press = exercise(conn, "Incline Dumbbell Press", primary=("chest",), secondary=("shoulders", "triceps"))
    exercise(conn, "Leg Curl", "machine", primary=("hamstrings",))
    mark_unavailable(conn, press, today=TODAY)
    found = client_factory(TODAY).get("/change-sets/exercises", params={"q": "inclined db press"}).json()
    assert found == [{"id": press, "name": "Incline Dumbbell Press", "equipment": "dumbbell",
                      "primary_muscles": ["chest"], "unavailable": True}]


def test_search_exercises_tool_calls_the_route(client_factory, conn):
    calf = exercise(conn, "Standing Calf Raise", "machine", primary=("calves",))
    tools = Tools(client_factory(TODAY), web_url="http://life.example:8000")
    result = tools.call("search_exercises", {"q": "calf raises"})
    assert result["isError"] is False
    assert [row["id"] for row in json.loads(result["content"][0]["text"])] == [calf]


def test_the_kinds_route_describes_program_lines_without_a_load(client_factory):
    kinds = client_factory(TODAY).get("/change-sets/kinds").json()
    slot = {field["name"]: field for field in kinds["slot_create"]["fields"]}
    assert set(slot) == {"card_id", "exercise_id", "target_sets", "rep_lo", "rep_hi", "position", "increment"}
    assert slot["card_id"]["reference"] is True and slot["card_id"]["refers_to"] == "card"
    habit = next(f for f in kinds["program_create"]["fields"] if f["name"] == "habit_id")
    assert (habit["required"], habit["reference"]) == (False, True)
    assert not any(field["name"] == "load" for kind in kinds.values() for field in kind["fields"])
