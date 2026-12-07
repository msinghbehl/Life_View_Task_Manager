"""Ticket 169 D6/D7: the routes and the MCP tool carry Standing facts."""
from __future__ import annotations

import json
from datetime import date

import pytest

from core.change_sets.approve import approve_change_set
from core.change_sets.store import ProposedLine, get_change_set, propose_change_set
from core.sources import Source
from core.standing_facts import live_facts, retire_fact
from mcp_server.tools import TOOLS, Tools

TODAY = date(2026, 12, 6)
PERSONAL = 5
BIKE = {"statement": "prefers the bike to running",
        "quote": "I hate running, keep cardio on the bike", "said_on": "2026-12-06"}
BIKE_VIEW = {"statement": BIKE["statement"], "quote": BIKE["quote"], "said_on": "2026-12-06"}


@pytest.fixture
def fact_id(conn) -> int:
    set_id = propose_change_set(conn, "remember", [
        ProposedLine("standing_fact_add", BIKE, "you said so", "chat"),
    ], TODAY)
    approve_change_set(conn, set_id, TODAY, Source.WEB)
    return live_facts(conn)[0].id


def _task_citing(fact: int | None, source: str = "standing_fact") -> dict:
    return {"kind": "task_create", "payload": {"area_id": PERSONAL, "body": "Book a bike fit"},
            "reason": "you prefer the bike", "reason_source": source, "reason_fact_id": fact}


def test_context_lists_live_facts_only(client_factory, conn, fact_id):
    other = propose_change_set(conn, "more", [ProposedLine(
        "standing_fact_add", {**BIKE, "statement": "budget is tight", "quote": "money's tight"},
        "you said so", "chat")], TODAY)
    approve_change_set(conn, other, TODAY, Source.WEB)
    retire_fact(conn, fact_id, None)
    facts = client_factory(TODAY).get("/change-sets/context").json()["standing_facts"]
    assert facts == [{"id": fact_id + 1, "statement": "budget is tight", "quote": "money's tight",
                      "said_on": "2026-12-06"}]


def test_the_standing_facts_route_lists_live_facts(client_factory, fact_id):
    assert client_factory(TODAY).get("/change-sets/standing-facts").json() == [
        {"id": fact_id, **BIKE_VIEW},
    ]


def test_propose_route_accepts_reason_fact_id_and_pending_carries_the_cited_fact(
    client_factory, conn, fact_id
):
    client = client_factory(TODAY)
    response = client.post("/change-sets", json={"summary": "Bike", "lines": [
        _task_citing(fact_id), {**_task_citing(None, "chat"), "payload": {"area_id": PERSONAL, "body": "x"}},
    ]})
    assert response.status_code == 201, response.text
    assert get_change_set(conn, response.json()["id"]).lines[0].reason_fact_id == fact_id
    lines = client.get("/change-sets/pending").json()["lines"]
    assert lines[0]["cited_fact"] == {"id": fact_id, **BIKE_VIEW}
    assert lines[1]["cited_fact"] is None


def test_propose_route_refuses_a_citation_without_a_live_fact(client_factory, fact_id):
    response = client_factory(TODAY).post("/change-sets", json={"summary": "Bike", "lines": [
        _task_citing(fact_id + 50),
    ]})
    assert response.status_code == 422 and response.json()["position"] == 1


def test_kinds_route_describes_both_fact_kinds(client_factory):
    kinds = client_factory(TODAY).get("/change-sets/kinds").json()
    add = {f["name"]: f for f in kinds["standing_fact_add"]["fields"]}
    assert {name: f["type"] for name, f in add.items()} == {
        "statement": "string", "quote": "string", "said_on": "date"}
    retire = {f["name"]: f for f in kinds["standing_fact_retire"]["fields"]}
    assert retire["fact_id"]["reference"] is True


def _propose_schema() -> dict:
    propose = next(tool for tool in TOOLS if tool["name"] == "propose_change_set")
    return propose["inputSchema"]["properties"]["lines"]["items"]["properties"]


def test_the_propose_tool_offers_standing_fact_citations():
    schema = _propose_schema()
    assert schema["reason_source"]["enum"] == ["log", "chat", "standing_fact"]
    assert schema["reason_fact_id"]["type"] == "integer"


def test_the_propose_tool_passes_reason_fact_id_through(client_factory, conn, fact_id):
    tools = Tools(client_factory(TODAY), web_url="http://life.example:8000")
    result = tools.call("propose_change_set", {"summary": "Bike", "lines": [_task_citing(fact_id)]})
    assert result["isError"] is False, result
    pending = json.loads(tools.call("get_pending_change_set", {})["content"][0]["text"])
    assert pending["lines"][0]["cited_fact"]["id"] == fact_id
