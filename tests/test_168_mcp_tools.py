"""Ticket 168 D6/D8: each MCP tool is a thin call to the real FastAPI app."""
from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from core.change_sets.lines import ReasonSource
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from mcp_server.tools import TOOLS, Tools

TODAY = date(2026, 12, 6)
PERSONAL = 5
WEB_URL = "http://life.example:8000"


@pytest.fixture
def tools(client_factory) -> Tools:
    return Tools(client_factory(TODAY), web_url=WEB_URL)


def _text(result: dict) -> str:
    return "\n".join(part["text"] for part in result["content"])


def _task_line(body: str) -> dict:
    return {"kind": "task_create", "payload": {"area_id": PERSONAL, "body": body},
            "reason": "you said so", "reason_source": "chat"}


def test_the_tool_list_is_exactly_six_and_none_approves():
    assert sorted(tool["name"] for tool in TOOLS) == sorted([
        "get_life_view_context", "get_line_kinds", "propose_change_set",
        "get_pending_change_set", "discard_pending_change_set", "search_exercises",
    ])
    assert all(tool["inputSchema"]["type"] == "object" for tool in TOOLS)


def test_the_reason_sources_offered_are_ones_core_accepts():
    propose = next(tool for tool in TOOLS if tool["name"] == "propose_change_set")
    offered = propose["inputSchema"]["properties"]["lines"]["items"]["properties"]["reason_source"]["enum"]
    assert set(offered) <= {source.value for source in ReasonSource}


def test_context_reflects_a_seeded_habit(tools, conn):
    habit = create_habit(conn, PERSONAL, "Read", ScheduleKind.WEEKDAY_SET, date(2026, 12, 1),
                         weekdays=[0, 1, 2, 3, 4, 5, 6])
    for day in (2, 3, 4, 5):
        log_completion(conn, habit, date(2026, 12, day), TODAY, source=Source.WEB)
    result = tools.call("get_life_view_context", {})
    assert result["isError"] is False
    context = json.loads(_text(result))
    seen = next(h for h in context["habits"] if h["id"] == habit)
    assert seen["current_streak"] == 4
    assert seen["last_periods"]["outcomes"] == ["missed", "met", "met", "met", "met"]


def test_line_kinds_reads_the_kinds_route(tools):
    kinds = json.loads(_text(tools.call("get_line_kinds", {})))
    assert "habit_supersede" in kinds


def test_propose_returns_impacts_and_the_review_url(tools, conn):
    result = tools.call("propose_change_set", {"summary": "Errands", "lines": [_task_line("Post a parcel")]})
    assert result["isError"] is False
    text = _text(result)
    assert 'Line 1: New Task "Post a parcel"' in text
    assert text.endswith(f"Review and approve at {WEB_URL}/changes, then tap ✅ in Telegram.")
    assert conn.execute("SELECT status FROM change_set").fetchone()["status"] == "pending"


def test_a_refused_set_is_an_error_naming_the_line(tools, conn):
    bad = {**_task_line("Nope"), "reason": "   "}
    result = tools.call("propose_change_set", {"summary": "Bad", "lines": [_task_line("Fine"), bad]})
    assert result["isError"] is True
    assert _text(result) == "Line 2 refused: reason must not be empty — revise and propose again."
    assert conn.execute("SELECT COUNT(*) FROM change_set").fetchone()[0] == 0


def test_pending_then_discard(tools, conn):
    assert json.loads(_text(tools.call("get_pending_change_set", {}))) is None
    tools.call("propose_change_set", {"summary": "Errands", "lines": [_task_line("Post a parcel")]})
    pending = json.loads(_text(tools.call("get_pending_change_set", {})))
    result = tools.call("discard_pending_change_set", {"change_set_id": pending["id"]})
    assert result["isError"] is False
    assert conn.execute("SELECT status FROM change_set").fetchone()["status"] == "discarded"
    assert json.loads(_text(tools.call("get_pending_change_set", {}))) is None


def test_another_http_error_carries_status_and_detail(tools):
    result = tools.call("discard_pending_change_set", {"change_set_id": 999})
    assert result["isError"] is True
    assert _text(result) == "Life View answered 404: Change set id=999 does not exist"


def test_an_unreachable_api_is_an_error():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = httpx.Client(base_url="http://127.0.0.1:8000", transport=httpx.MockTransport(refuse))
    result = Tools(client, web_url=WEB_URL).call("get_life_view_context", {})
    assert result["isError"] is True
    assert _text(result) == "Life View is not reachable at http://127.0.0.1:8000"
