"""Ticket 168 D3-D5: the agent's read, kinds and propose routes."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.change_sets.approve import approve_change_set
from core.change_sets.lines import LineKind
from core.change_sets.store import ProposedLine, propose_change_set
from core.economy.xp_rates import EconomyEntityKind, set_entity_weight
from core.entries import create_entry
from core.goal_progress import LinkedKind, link_to_goal
from core.goals import GoalKind, MeasureKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 12, 6)
PERSONAL = 5
FITNESS = 1
DAILY = [0, 1, 2, 3, 4, 5, 6]


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


@pytest.fixture
def seeded(conn: sqlite3.Connection) -> dict[str, int]:
    """A daily Habit done Nov 20-24, Nov 28-30 and Dec 2-5 (Best 5, streak 4,
    Dec 1 missed); a 2000-calorie daily Cap from Nov 30, breached on Dec 3."""
    habit = create_habit(conn, PERSONAL, "Stretch", ScheduleKind.WEEKDAY_SET,
                         date(2026, 11, 20), weekdays=DAILY)
    done = (_days(date(2026, 11, 20), date(2026, 11, 24)) + _days(date(2026, 11, 28), date(2026, 11, 30))
            + _days(date(2026, 12, 2), date(2026, 12, 5)))
    for day in done:
        log_completion(conn, habit, day, TODAY, source=Source.WEB)
    allowance = create_allowance(conn, FITNESS, "Calories", Direction.CAP, AllowancePeriod.DAY,
                                 Unit.CALORIES, 2000, date(2026, 11, 30))
    create_entry(conn, 2500, Unit.CALORIES, date(2026, 12, 3), [allowance], TODAY, source=Source.WEB)
    goal = create_goal(conn, PERSONAL, "Flexible", GoalKind.DATED, target_date=date(2027, 3, 1),
                       unit=Unit.COUNT, measure_kind=MeasureKind.SUM, start_value=0, target_value=100)
    task = create_item(conn, Kind.TASK, "Buy a mat", PERSONAL, date(2026, 12, 10), source=Source.WEB)
    link_to_goal(conn, goal, LinkedKind.HABIT, habit)
    link_to_goal(conn, goal, LinkedKind.TASK, task)
    set_entity_weight(conn, EconomyEntityKind.HABIT, habit, 3, date(2026, 11, 20))
    return {"habit": habit, "allowance": allowance, "goal": goal, "task": task}


def _by_id(rows: list[dict], entity_id: int) -> dict:
    return next(row for row in rows if row["id"] == entity_id)


def test_context_folds_a_habits_adherence(client_factory, seeded):
    body = client_factory(TODAY).get("/change-sets/context").json()
    habit = _by_id(body["habits"], seeded["habit"])
    assert habit["name"] == "Stretch" and habit["area_id"] == PERSONAL and habit["weight"] == "heavy"
    assert habit["schedule"] == {"kind": "weekday_set", "weekdays": DAILY, "n_per_week": None,
                                 "effective_from": "2026-11-20"}
    assert habit["current_streak"] == 4 and habit["best"] == 5
    assert habit["last_periods"] == {
        "met": 7, "missed": 1, "paused": 0,
        "outcomes": ["met", "met", "met", "missed", "met", "met", "met", "met"],
    }


def test_context_folds_an_allowances_adherence(client_factory, seeded):
    body = client_factory(TODAY).get("/change-sets/context").json()
    allowance = _by_id(body["allowances"], seeded["allowance"])
    assert (allowance["direction"], allowance["period"], allowance["unit"]) == ("cap", "day", "CALORIES")
    assert allowance["bound"] == {"amount": 2000, "effective_from": "2026-11-30"}
    assert allowance["weight"] == "standard"
    assert allowance["current_streak"] == 2 and allowance["best"] == 3
    assert allowance["last_periods"] == {
        "met": 5, "missed": 1, "paused": 0,
        "outcomes": ["met", "met", "met", "missed", "met", "met"],
    }


def test_context_lists_goals_tasks_and_areas(client_factory, seeded):
    body = client_factory(TODAY).get("/change-sets/context").json()
    assert {"id": PERSONAL, "label": "Personal"} in body["areas"]
    assert all(area["label"] != "Unsorted" for area in body["areas"])
    goal = _by_id(body["goals"], seeded["goal"])
    assert goal["kind"] == "dated" and goal["target_date"] == "2027-03-01" and goal["status"] == "active"
    assert goal["measure"] == {"unit": "COUNT", "kind": "sum", "start": 0, "target": 100, "current": 0}
    assert goal["linked"] == {"habit": [seeded["habit"]], "allowance": [], "task": [seeded["task"]]}
    task = _by_id(body["open_tasks"], seeded["task"])
    assert task == {"id": seeded["task"], "body": "Buy a mat", "area_id": PERSONAL,
                    "due_date": "2026-12-10", "goal_ids": [seeded["goal"]]}


def test_context_shows_pending_and_applied_sets(client_factory, conn, seeded):
    applied = propose_change_set(conn, "Add a task", [
        ProposedLine("task_create", {"area_id": PERSONAL, "body": "Book a class"}, "you said", "chat"),
    ], TODAY)
    approve_change_set(conn, applied, TODAY, Source.BOT)
    pending = propose_change_set(conn, "Drop stretching", [
        ProposedLine("habit_archive", {"habit_id": seeded["habit"]}, "7 of 8 met", "log"),
    ], TODAY)
    body = client_factory(TODAY).get("/change-sets/context").json()
    assert body["pending_change_set"]["id"] == pending
    assert [s["id"] for s in body["applied_change_sets"]] == [applied]
    line = body["applied_change_sets"][0]["lines"][0]
    assert (line["kind"], line["reason"], line["reason_source"]) == ("task_create", "you said", "chat")
    assert line["shown_impact"].startswith("New Task")


def test_kinds_lists_every_line_kind_from_the_dataclasses(client_factory):
    kinds = client_factory(TODAY).get("/change-sets/kinds").json()
    assert sorted(kinds) == sorted(kind.value for kind in LineKind)
    fields = {f["name"]: f for f in kinds["goal_link"]["fields"]}
    assert fields["goal_id"]["reference"] is True and fields["goal_id"]["required"] is True
    assert fields["entity_kind"]["enum"] == ["task", "habit", "allowance"]
    assert fields["entity_kind"]["reference"] is False
    habit = {f["name"]: f for f in kinds["habit_create"]["fields"]}
    assert habit["schedule_kind"]["enum"] == ["weekday_set", "n_per_week"]
    assert habit["weekdays"]["required"] is False and habit["weekdays"]["type"] == "array"
    weight = {f["name"]: f for f in kinds["weight_set"]["fields"]}
    assert weight["weight"]["enum"] == ["light", "standard", "heavy"]


def test_propose_stores_a_pending_set(client_factory, conn):
    response = client_factory(TODAY).post("/change-sets", json={"summary": "Get driving", "lines": [
        {"kind": "task_create", "payload": {"area_id": PERSONAL, "body": "Book test"},
         "reason": "you said", "reason_source": "chat"},
    ]})
    assert response.status_code == 201
    body = response.json()
    assert body["lines"][0]["position"] == 1 and body["lines"][0]["shown_impact"].startswith("New Task")
    row = conn.execute("SELECT status FROM change_set WHERE id = ?", (body["id"],)).fetchone()
    assert row["status"] == "pending"
    assert conn.execute("SELECT COUNT(*) FROM item WHERE body = 'Book test'").fetchone()[0] == 0


def test_propose_refusal_is_422_naming_the_line(client_factory, conn):
    response = client_factory(TODAY).post("/change-sets", json={"summary": "Bad", "lines": [
        {"kind": "task_create", "payload": {"area_id": PERSONAL, "body": "Fine"},
         "reason": "you said", "reason_source": "chat"},
        {"kind": "habit_bogus", "payload": {}, "reason": "you said", "reason_source": "chat"},
    ]})
    assert response.status_code == 422
    assert response.json() == {"position": 2, "message": "unknown kind 'habit_bogus'"}
    assert conn.execute("SELECT COUNT(*) FROM change_set").fetchone()[0] == 0
