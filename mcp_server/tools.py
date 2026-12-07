"""The agent's six tools, each one HTTP call to Life View (ticket 168 D6, D8).

⚠️ None approves, deselects or asks for approval (LVTM-0042): the person
does that on the review screen and in Telegram. `tests/test_168_mcp_tools.py`
pins the list at exactly these six.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx

_NO_ARGS: dict[str, Any] = {"type": "object", "properties": {}, "additionalProperties": False}

_LINE_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "description": "A kind from get_line_kinds."},
        "payload": {"type": "object", "description": "That kind's fields, as get_line_kinds lists them."},
        "reason": {"type": "string", "description": "Quotes a figure from the context, or the user's words."},
        "reason_source": {"type": "string", "enum": ["log", "chat", "standing_fact"]},
        "reason_fact_id": {
            "type": "integer",
            "description": "The id of the live Standing fact the reason cites. Required with "
                           "reason_source standing_fact, forbidden with any other.",
        },
    },
    "required": ["kind", "payload", "reason", "reason_source"],
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "get_life_view_context",
        "description": "Areas, Goals, Habits and Allowances with their streaks, Bests and last 8 "
                       "closed periods, their versions and last 30 days of records, open Tasks, "
                       "Standing facts, the pending Change set and recently applied ones, each "
                       "Program with its Cards, Slots, cardio Slots, Coverage and cardio minutes, "
                       "and the equipment inventory.",
        "inputSchema": _NO_ARGS,
    },
    {
        "name": "get_line_kinds",
        "description": "Every Change set line kind and its payload fields. Call before proposing.",
        "inputSchema": _NO_ARGS,
    },
    {
        "name": "propose_change_set",
        "description": "Store a Change set as pending for the user to review and approve. "
                       "Replaces any earlier pending set. Applies nothing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "A one-line title for the set."},
                "lines": {"type": "array", "items": _LINE_SCHEMA, "minItems": 1},
            },
            "required": ["summary", "lines"],
        },
    },
    {
        "name": "get_pending_change_set",
        "description": "The pending Change set as the review screen shows it, or null.",
        "inputSchema": _NO_ARGS,
    },
    {
        "name": "discard_pending_change_set",
        "description": "Discard the pending Change set. Applies nothing.",
        "inputSchema": {
            "type": "object",
            "properties": {"change_set_id": {"type": "integer"}},
            "required": ["change_set_id"],
        },
    },
    {
        "name": "search_exercises",
        "description": "Exercises of one kind whose name matches q, best first: id, name, "
                       "equipment, primary muscles, and whether the user marked it unavailable.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Words of an exercise name."},
                "kind": {"type": "string", "enum": ["strength", "cardio"],
                         "description": "strength (the default) or cardio."},
            },
            "required": ["q"],
        },
    },
]


def _result(text: str, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": error}


def _json(body: Any) -> dict[str, Any]:
    return _result(json.dumps(body, indent=1, ensure_ascii=False))


def _detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text
    detail = body.get("detail", body) if isinstance(body, dict) else body
    return detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False)


class Tools:
    def __init__(self, client: httpx.Client, *, web_url: str) -> None:
        self._client = client
        self._web_url = web_url.rstrip("/")
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
            "get_life_view_context": lambda _: self._read("/change-sets/context"),
            "get_line_kinds": lambda _: self._read("/change-sets/kinds"),
            "propose_change_set": self._propose,
            "get_pending_change_set": lambda _: self._read("/change-sets/pending"),
            "discard_pending_change_set": self._discard,
            "search_exercises": self._search,
        }

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._handlers[name](arguments)
        except httpx.TransportError:
            return _result(f"Life View is not reachable at {str(self._client.base_url).rstrip('/')}",
                           error=True)

    def _failed(self, response: httpx.Response) -> dict[str, Any]:
        return _result(f"Life View answered {response.status_code}: {_detail(response)}", error=True)

    def _read(self, path: str) -> dict[str, Any]:
        response = self._client.get(path)
        return _json(response.json()) if response.is_success else self._failed(response)

    def _propose(self, arguments: dict[str, Any]) -> dict[str, Any]:
        response = self._client.post("/change-sets", json=arguments)
        if response.status_code == 422:
            body = response.json()
            if "position" in body:
                where = f"Line {body['position']}" if body["position"] else "The set"
                return _result(f"{where} refused: {body['message']} — revise and propose again.",
                               error=True)
            return _result(f"Refused: {_detail(response)} — revise and propose again.", error=True)
        if not response.is_success:
            return self._failed(response)
        body = response.json()
        lines = [f"Line {line['position']}: {line['shown_impact']}" for line in body["lines"]]
        return _result("\n".join([
            f"Proposed Change set {body['id']}, pending the user's review.", *lines,
            f"Review and approve at {self._web_url}/changes, then tap ✅ in Telegram.",
        ]))

    def _search(self, arguments: dict[str, Any]) -> dict[str, Any]:
        q = arguments.get("q")
        if not isinstance(q, str) or not q.strip():
            return _result("q must be the words of an exercise name", error=True)
        params = {"q": q, **({"kind": arguments["kind"]} if "kind" in arguments else {})}
        response = self._client.get("/change-sets/exercises", params=params)
        return _json(response.json()) if response.is_success else self._failed(response)

    def _discard(self, arguments: dict[str, Any]) -> dict[str, Any]:
        set_id = arguments.get("change_set_id")
        if isinstance(set_id, bool) or not isinstance(set_id, int):
            return _result("change_set_id must be an integer", error=True)
        response = self._client.post(f"/change-sets/{set_id}/discard")
        if not response.is_success:
            return self._failed(response)
        return _result(f"Discarded Change set {set_id}. Nothing was applied.")
