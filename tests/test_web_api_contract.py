"""Every API call the web app makes names a route this server has.

The web client and FastAPI share no types, so nothing failed when the UI
called a route that did not exist: nine surfaces (Entries, Supersede/
Correct/history, Habit backfill, Motivation, Inbox retry, the coaching
archive, lost/forgone, overdue Goals, Sweep) shipped against routes that
were never written, each hook's broad `catch` reading the 404 as "empty"
(CLAUDE.md, post-launch stabilization). This reads every
`api.get/post/patch/put/delete(...)` call in `web/src` and requires a
FastAPI route with the same method whose path matches segment by segment.

A `${...}` segment on the client matches any route segment; a literal one
must match a literal or a `{param}`. A query string, or a template
expression glued onto the end of a literal segment (`${buildQuery(...)}`),
is not part of the path.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


from api import app

WEB_SRC = Path(__file__).resolve().parent.parent / "web" / "src"
CALL = re.compile(r"\bapi\.(get|post|patch|put|delete)\b")


@dataclass(frozen=True)
class ClientCall:
    method: str
    path: str
    where: str


def _skip_generic(text: str, i: int) -> int:
    """Index just past a balanced `<...>` starting at `i`, or `i` if none."""
    if i >= len(text) or text[i] != "<":
        return i
    depth = 0
    for j in range(i, len(text)):
        depth += {"<": 1, ">": -1}.get(text[j], 0)
        if depth == 0:
            return j + 1
    raise ValueError("unbalanced generic")


def _read_literal(text: str, i: int) -> str | None:
    """The string/template literal opening at `i` (after whitespace), with
    `${...}` expressions kept verbatim, or None if the argument is not a
    literal."""
    while i < len(text) and text[i].isspace():
        i += 1
    if i >= len(text) or text[i] not in "'\"`":
        return None
    quote, j, depth = text[i], i + 1, 0
    while j < len(text):
        if quote == "`" and text.startswith("${", j):
            depth += 1
            j += 2
            continue
        if depth and text[j] == "}":
            depth -= 1
        elif depth and text[j] == "{":
            depth += 1
        elif not depth and text[j] == quote:
            return text[i + 1 : j]
        j += 1
    raise ValueError("unterminated literal")


def client_calls(src: Path = WEB_SRC) -> tuple[list[ClientCall], list[str]]:
    calls: list[ClientCall] = []
    unreadable: list[str] = []
    for file in sorted([*src.rglob("*.ts"), *src.rglob("*.tsx")]):
        text = file.read_text()
        for m in CALL.finditer(text):
            i = _skip_generic(text, m.end())
            if i >= len(text) or text[i] != "(":
                continue  # `api.get` mentioned, not called
            where = f"{file.relative_to(src.parent)}:{text.count(chr(10), 0, m.start()) + 1}"
            literal = _read_literal(text, i + 1)
            if literal is None:
                unreadable.append(where)
            else:
                calls.append(ClientCall(m.group(1).upper(), literal, where))
    return calls, unreadable


def _client_segments(path: str) -> list[str | None]:
    """Literal segments as strings, `${...}` segments as None (wildcard)."""
    path = path.split("?", 1)[0]
    segments: list[str | None] = []
    for seg in path.strip("/").split("/"):
        if seg.startswith("${"):
            segments.append(None)
        else:
            segments.append(seg.split("${", 1)[0])  # glued-on query builder
    return segments


def _matches(client: list[str | None], route: list[str]) -> bool:
    if len(client) != len(route):
        return False
    return all(c is None or c == r or (r.startswith("{") and r.endswith("}")) for c, r in zip(client, route))


def server_routes() -> list[tuple[str, list[str]]]:
    # The OpenAPI schema, not `app.routes`: FastAPI wraps each
    # `include_router` in an opaque object there, so walking it finds only
    # the routes declared on `app` itself.
    return [
        (method.upper(), path.strip("/").split("/"))
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    ]


def missing_routes(src: Path = WEB_SRC) -> list[str]:
    routes = server_routes()
    calls, unreadable = client_calls(src)
    problems = [f"{where}: path is not a literal, so it cannot be checked" for where in unreadable]
    for call in calls:
        segments = _client_segments(call.path)
        if not any(method == call.method and _matches(segments, route) for method, route in routes):
            problems.append(f"{call.where}: {call.method} {call.path} -- no such route in api.py")
    return problems


def test_the_web_client_finds_its_calls() -> None:
    # Guards the parser: if it stops seeing calls, the contract below
    # would pass vacuously.
    calls, _ = client_calls()
    assert len(calls) >= 60


def test_every_web_api_call_names_a_real_route() -> None:
    problems = missing_routes()
    assert not problems, "Web calls with no matching FastAPI route:\n" + "\n".join(problems)
