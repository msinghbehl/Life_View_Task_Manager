"""Ticket 147b -- the three routes: plan, read, edit a weight target.

Every body is a whitelist (`extra="forbid"`) with each field typed `Any`, so
a wrong-typed value reaches the refusal and is answered in words (ticket 32).
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.goals import GoalKind, create_goal, get_goal

DEC1 = date(2026, 12, 1)
PLAN = {
    "target_date": "2027-04-30",
    "start_value": 2150,
    "target_value": 1850,
    "weight_targets": [2090, 2030, 1970, 1910, 1850],
}


def _goal(conn: sqlite3.Connection) -> int:
    area = conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]
    return create_goal(conn, area, "Outcome goal", GoalKind.OPEN_ENDED)


def test_plan_answers_the_checkpoints_fold(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _goal(conn)
    response = client_factory(DEC1).post(f"/goals/{goal_id}/plan", json=PLAN)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["goal_id"], body["today"], body["current_due_on"]) == (goal_id, "2026-12-01", "2026-12-31")
    assert [(c["kind"], c["due_on"]) for c in body["checkpoints"][:2]] == [
        ("weight", "2026-12-31"), ("strength", "2026-12-31"),
    ]
    assert len(body["checkpoints"]) == 10
    assert get_goal(conn, goal_id)["kind"] == "dated"


@pytest.mark.parametrize(
    ("change", "status", "words"),
    [
        ({"start_value": "215.0"}, 400, "start_value must be an integer"),
        ({"target_date": "Apr 30"}, 400, "YYYY-MM-DD"),
        ({"target_date": "2026-11-30"}, 400, "past"),
        ({"weight_targets": "even"}, 400, "list of integers"),
        ({"weight_targets": [2090, 2030, 1850]}, 400, "expected 5 weight targets"),
        ({"weight_targets": [2090, 2030, 1970, 1910, 185.0]}, 400, "must be an integer"),
        ({"target_value": 2150}, 400, "must differ"),
        ({"unit": "GRAMS"}, 422, "extra"),
    ],
    ids=["string-start", "bad-date", "past-date", "targets-not-a-list", "wrong-count", "float-target",
         "degenerate", "unknown-field"],
)
def test_plan_refuses_in_words_and_writes_nothing(
    conn: sqlite3.Connection, client_factory, change: dict, status: int, words: str,
) -> None:
    goal_id = _goal(conn)
    response = client_factory(DEC1).post(f"/goals/{goal_id}/plan", json={**PLAN, **change})
    assert response.status_code == status
    assert words in response.text
    assert get_goal(conn, goal_id)["kind"] == "open_ended"
    assert conn.execute("SELECT COUNT(*) FROM goal_reading").fetchone()[0] == 0


def test_an_unknown_goal_is_a_404(client_factory) -> None:
    client = client_factory(DEC1)
    assert client.post("/goals/999/plan", json=PLAN).status_code == 404
    assert client.get("/goals/999/checkpoints").status_code == 404


def test_read_takes_an_explicit_today_and_an_unplanned_goal_has_none(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _goal(conn)
    client = client_factory(DEC1)
    assert client.get(f"/goals/{goal_id}/checkpoints").json()["checkpoints"] == []
    client.post(f"/goals/{goal_id}/plan", json=PLAN)
    body = client.get(f"/goals/{goal_id}/checkpoints", params={"today": "2027-02-01"}).json()
    assert (body["today"], body["current_due_on"]) == ("2027-02-01", "2027-02-28")


def test_patch_edits_an_open_weight_target_and_refuses_the_rest(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _goal(conn)
    client = client_factory(DEC1)
    checkpoints = client.post(f"/goals/{goal_id}/plan", json=PLAN).json()["checkpoints"]
    jan_weight = next(c["id"] for c in checkpoints if c["kind"] == "weight" and c["due_on"] == "2027-01-31")
    jan_strength = next(c["id"] for c in checkpoints if c["kind"] == "strength" and c["due_on"] == "2027-01-31")
    url = f"/goals/{goal_id}/checkpoints"

    ok = client.patch(f"{url}/{jan_weight}", json={"target_value": 2040})
    assert ok.status_code == 200
    assert [c["target_value"] for c in ok.json()["checkpoints"] if c["kind"] == "weight"][1] == 2040

    assert client.patch(f"{url}/{jan_weight}", json={"target_value": 2040}).status_code == 400
    assert "integer" in client.patch(f"{url}/{jan_weight}", json={"target_value": "204.0"}).text
    assert client.patch(f"{url}/{jan_strength}", json={"target_value": 2040}).status_code == 400
    assert client.patch(f"{url}/{jan_weight}", json={"due_on": "2027-01-15"}).status_code == 422
    assert client.patch(f"{url}/99999", json={"target_value": 2040}).status_code == 404
    closed = client_factory(date(2027, 2, 1)).patch(f"{url}/{jan_weight}", json={"target_value": 2035})
    assert (closed.status_code, "passed" in closed.text) == (400, True)
