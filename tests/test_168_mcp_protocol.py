"""Ticket 168 D1/D2/D7 and LVTM-0042: `python -m mcp_server` speaks MCP over
stdio, and never holds a database handle."""
from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MCP_SERVER = ROOT / "mcp_server"
CLOSED_PORT_URL = "http://127.0.0.1:9"
SIX = {"get_life_view_context", "get_line_kinds", "propose_change_set",
       "get_pending_change_set", "discard_pending_change_set", "search_exercises"}


def _run(messages: list[dict | str], api_url: str = CLOSED_PORT_URL) -> subprocess.CompletedProcess:
    stdin = "".join((m if isinstance(m, str) else json.dumps(m)) + "\n" for m in messages)
    env = {**os.environ, "LIFEVIEW_API_URL": api_url}
    env.pop("LIFEVIEW_WEB_URL", None)
    return subprocess.run([sys.executable, "-m", "mcp_server"], input=stdin, capture_output=True,
                          text=True, cwd=ROOT, env=env, timeout=30)


def _responses(messages: list[dict | str]) -> dict:
    out = _run(messages).stdout.splitlines()
    parsed = [json.loads(line) for line in out]
    assert all(r["jsonrpc"] == "2.0" and ("result" in r) != ("error" in r) for r in parsed)
    return {r["id"]: r for r in parsed}


def _request(rid: int, method: str, params: dict | None = None) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "method": method, **({"params": params} if params else {})}


INITIALIZE = _request(1, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                        "clientInfo": {"name": "test", "version": "0"}})


def test_initialize_answers_with_server_info_tools_and_instructions():
    result = _responses([INITIALIZE])[1]["result"]
    assert result["protocolVersion"] == "2025-03-26"
    assert result["serverInfo"]["name"] == "life-view"
    assert "tools" in result["capabilities"]
    instructions = result["instructions"]
    assert "get_line_kinds" in instructions and "reason_source" in instructions
    assert len(instructions.splitlines()) < 60


def test_an_unknown_protocol_version_gets_the_latest():
    unknown = _request(1, "initialize", {"protocolVersion": "1999-01-01", "capabilities": {}})
    assert _responses([unknown])[1]["result"]["protocolVersion"] == "2025-06-18"


def test_a_session_lists_exactly_six_tools_and_stdout_is_only_json_rpc():
    responses = _responses([
        INITIALIZE,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        _request(2, "tools/list"),
        _request(3, "ping"),
        _request(4, "resources/list"),
        _request(5, "tools/call", {"name": "get_life_view_context", "arguments": {}}),
        _request(6, "tools/call", {"name": "approve_change_set", "arguments": {}}),
    ])
    assert sorted(responses) == [1, 2, 3, 4, 5, 6]
    tools = responses[2]["result"]["tools"]
    assert {tool["name"] for tool in tools} == SIX
    assert all(tool["inputSchema"]["type"] == "object" and tool["description"] for tool in tools)
    assert responses[3]["result"] == {}
    assert responses[4]["error"]["code"] == -32601
    unreachable = responses[5]["result"]
    assert unreachable["isError"] is True
    assert unreachable["content"][0]["text"] == f"Life View is not reachable at {CLOSED_PORT_URL}"
    assert responses[6]["error"]["code"] == -32602


def test_malformed_json_is_a_parse_error():
    response = json.loads(_run(["{not json"]).stdout)
    assert response["id"] is None and response["error"]["code"] == -32700


def test_a_non_http_api_url_fails_fast():
    result = _run([INITIALIZE], api_url="file:///lifeview.db")
    assert result.returncode != 0 and result.stdout == ""
    assert "LIFEVIEW_API_URL" in result.stderr


def test_mcp_server_never_imports_a_database_or_an_approver():
    forbidden = {"sqlite3", "core.db", "core.change_sets.approve"}
    offenders = []
    for module in MCP_SERVER.rglob("*.py"):
        for node in ast.walk(ast.parse(module.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
            offenders += [f"{module.name}: {name}" for name in names if name in forbidden]
    assert offenders == []


def test_running_the_server_loads_no_database_module():
    probe = ("import sys, mcp_server.__main__, mcp_server.tools, mcp_server.protocol; "
             "print(sorted(m for m in ('sqlite3', '_sqlite3', 'core.db') if m in sys.modules))")
    result = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, cwd=ROOT,
                            timeout=30)
    assert result.stdout.strip() == "[]", result.stderr
