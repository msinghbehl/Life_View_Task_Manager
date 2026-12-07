"""Ticket 167 D5: the web reviews a Change set and asks for approval; no HTTP
route approves one (LVTM-0042)."""
from __future__ import annotations

import ast
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from core.change_sets.requests import selection_fingerprint
from core.change_sets.store import ProposedLine, get_change_set, propose_change_set

TODAY = date(2026, 12, 6)
PERSONAL = 5
API_ROUTES = Path(__file__).resolve().parent.parent / "api_routes"


@pytest.fixture
def set_id(conn: sqlite3.Connection) -> int:
    lines = [
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Book driving test"}, "you said", "chat"),
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Renew licence"}, "8 of 30 days", "log"),
    ]
    return propose_change_set(conn, "Get driving", lines, TODAY)


def test_pending_is_null_without_a_set(client_factory):
    response = client_factory(TODAY).get("/change-sets/pending")
    assert response.status_code == 200 and response.json() is None


def test_pending_lists_every_line(client_factory, set_id):
    body = client_factory(TODAY).get("/change-sets/pending").json()
    assert body["id"] == set_id and body["summary"] == "Get driving"
    assert body["approval_requested"] is False
    assert [(line["position"], line["kind"], line["reason_source"], line["selected"])
            for line in body["lines"]] == [(1, "task_create", "chat", True), (2, "task_create", "log", True)]
    assert body["lines"][1]["reason"] == "8 of 30 days"
    assert body["lines"][0]["shown_impact"].startswith("New Task")


def test_deselect_and_reselect(client_factory, conn, set_id):
    client = client_factory(TODAY)
    response = client.put(f"/change-sets/{set_id}/lines/2/selected", json={"selected": False})
    assert response.status_code == 200
    assert [line["selected"] for line in response.json()["lines"]] == [True, False]
    assert [line.selected for line in get_change_set(conn, set_id).lines] == [True, False]


def test_approval_request_records_the_fingerprint(client_factory, conn, set_id):
    client = client_factory(TODAY)
    client.put(f"/change-sets/{set_id}/lines/1/selected", json={"selected": False})
    response = client.post(f"/change-sets/{set_id}/approval-request")
    assert response.status_code == 202
    row = conn.execute("SELECT * FROM change_set_approval_request").fetchone()
    assert row["id"] == response.json()["request_id"]
    assert row["fingerprint"] == selection_fingerprint(get_change_set(conn, set_id))
    assert client.get("/change-sets/pending").json()["approval_requested"] is True
    client.put(f"/change-sets/{set_id}/lines/1/selected", json={"selected": True})
    assert client.get("/change-sets/pending").json()["approval_requested"] is False
    assert conn.execute("SELECT COUNT(*) FROM item WHERE body = 'Renew licence'").fetchone()[0] == 0


def test_discard(client_factory, conn, set_id):
    client = client_factory(TODAY)
    assert client.post(f"/change-sets/{set_id}/discard").status_code == 200
    assert client.get("/change-sets/pending").json() is None
    response = client.post(f"/change-sets/{set_id}/approval-request")
    assert response.status_code == 400 and "not pending" in response.json()["detail"]


@pytest.mark.parametrize(("method", "path", "body"), [
    ("put", "/change-sets/999/lines/1/selected", {"selected": False}),
    ("put", "/change-sets/{id}/lines/9/selected", {"selected": False}),
    ("post", "/change-sets/999/approval-request", None),
    ("post", "/change-sets/999/discard", None),
])
def test_missing_is_404(client_factory, set_id, method, path, body):
    client = client_factory(TODAY)
    response = getattr(client, method)(path.format(id=set_id), **({"json": body} if body else {}))
    assert response.status_code == 404


def test_no_selection_refuses_the_request(client_factory, set_id):
    client = client_factory(TODAY)
    for position in (1, 2):
        client.put(f"/change-sets/{set_id}/lines/{position}/selected", json={"selected": False})
    response = client.post(f"/change-sets/{set_id}/approval-request")
    assert response.status_code == 400 and "no line is selected" in response.json()["detail"]


def test_no_route_approves():
    from api import app

    # The OpenAPI paths, not `app.routes`: this FastAPI wraps each included
    # router opaquely there (see tests/test_web_api_contract.py).
    paths = [path for path in app.openapi()["paths"] if "approv" in path]
    assert paths == ["/change-sets/{set_id}/approval-request"]


def test_no_api_module_imports_an_approver():
    forbidden = {"approve_change_set", "answer_request"}
    offenders = []
    for module in API_ROUTES.rglob("*.py"):
        for node in ast.walk(ast.parse(module.read_text())):
            names = []
            if isinstance(node, ast.ImportFrom):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.Attribute):
                names = [node.attr]
            offenders += [f"{module.name}: {name}" for name in names if name in forbidden]
    assert offenders == []
