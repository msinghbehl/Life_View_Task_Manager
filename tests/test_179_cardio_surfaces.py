"""Ticket 179 D5: the agent reads each Card's cardio Slots at the range the
progression fold opens them at, the Program's planned and logged cardio
minutes against the band, and searches cardio Exercises with `kind`. The
kinds route marks the range as refused on an edit. Still six tools."""
from __future__ import annotations

import json
from datetime import date

from mcp_server.tools import TOOLS, Tools
from tests.test_179_cardio_lines import RANGE_REFUSED, hybrid, ride_to_the_top  # noqa: F401

TODAY = date(2026, 12, 6)


def test_context_carries_cardio_slots_at_their_progressed_range(client_factory, conn, hybrid):  # noqa: F811
    ride_to_the_top(conn, hybrid)
    context = client_factory(TODAY).get("/change-sets/context").json()
    [gym] = context["programs"]
    push = next(card for card in gym["cards"] if card["name"] == "Push day")
    assert push["cardio_slots"] == [
        {"id": hybrid["elliptical_slot"], "exercise_id": hybrid["elliptical"], "exercise": "Elliptical",
         "min_lo": 20, "min_hi": 30, "zone": 2, "increment": None, "notes": None},
        {"id": hybrid["bike_slot"], "exercise_id": hybrid["bike"], "exercise": "Stationary Bike",
         "min_lo": 30, "min_hi": 40, "zone": 2, "increment": None, "notes": None},
    ]
    # One 35-minute ride on Dec 1: 35 a week over 7 days, 35 x 7/30 over 30.
    assert gym["cardio"] == {
        "planned_weekly_minutes": "75", "logged_weekly_minutes": {"7d": "35", "30d": "8.2"},
        "band": {"lo": 150, "hi": 300},
    }


def test_search_exercises_takes_a_kind_and_defaults_to_strength(client_factory, conn, hybrid):  # noqa: F811
    client = client_factory(TODAY)
    cardio = client.get("/change-sets/exercises", params={"q": "bike", "kind": "cardio"}).json()
    assert [row["name"] for row in cardio] == ["Stationary Bike"]
    assert client.get("/change-sets/exercises", params={"q": "bike"}).json() == []
    assert client.get("/change-sets/exercises", params={"q": "bike", "kind": "yoga"}).status_code == 422

    tools = Tools(client, web_url="http://life.example:8000")
    found = tools.call("search_exercises", {"q": "treadmill", "kind": "cardio"})
    assert found["isError"] is False
    assert [row["id"] for row in json.loads(found["content"][0]["text"])] == [hybrid["treadmill"]]
    schema = next(tool for tool in TOOLS if tool["name"] == "search_exercises")
    assert schema["inputSchema"]["properties"]["kind"]["enum"] == ["strength", "cardio"]
    assert "strength" in schema["inputSchema"]["properties"]["kind"]["description"]


def test_the_kinds_route_describes_cardio_lines(client_factory):
    kinds = client_factory(TODAY).get("/change-sets/kinds").json()
    create = {field["name"]: field for field in kinds["cardio_slot_create"]["fields"]}
    assert create["exercise_id"]["refers_to"] == "exercise"
    assert all(create[name]["required"] for name in ("card_id", "exercise_id", "min_lo", "min_hi", "zone"))
    edit = {field["name"]: field for field in kinds["cardio_slot_edit"]["fields"]}
    assert edit["min_lo"]["refused"] == RANGE_REFUSED and edit["min_hi"]["refused"] == RANGE_REFUSED
    assert "refused" not in edit["zone"]
    assert set(kinds["cardio_exercise_add"]["fields"][0]) >= {"name", "type"}
