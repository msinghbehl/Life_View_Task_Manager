"""`GET /areas/summary` -- one request behind the Areas hub's per-Area rows.

Nothing here is stored: counts, highlights, the week's Marks and the best
streak are all folds over the same `core` functions the Area page's widgets
call (LVTM-0006). The week's Marks are the one place an Area-scoped
heatmap exists, so they are compared against `mark_for_day` and against
the global heatmap widget, never against a figure this test computed
itself.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from fastapi.testclient import TestClient

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy.heatmap import mark_for_day
from core.entries import create_entry
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.units import Unit

TODAY = date(2024, 6, 15)
EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]


def _area_id(conn: sqlite3.Connection, label: str) -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _row(client: TestClient, area_id: int) -> dict:
    items = client.get("/areas/summary").json()["items"]
    return next(i for i in items if i["area_id"] == area_id)


def _seed_fitness(conn: sqlite3.Connection) -> int:
    fitness = _area_id(conn, "Fitness")
    weight = create_goal(
        conn, fitness, "Body weight", GoalKind.OPEN_ENDED,
        unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=1900, target_value=1750,
    )
    add_reading(conn, weight, 1850, TODAY - timedelta(days=5), TODAY, source=Source.SCRIPT)
    add_reading(conn, weight, 1821, TODAY, TODAY, source=Source.SCRIPT)
    create_goal(conn, fitness, "Run a 10k", GoalKind.DATED, target_date=TODAY + timedelta(days=30))
    gym = create_habit(conn, fitness, "Gym", ScheduleKind.WEEKDAY_SET, date(2024, 6, 1), weekdays=EVERY_DAY)
    for back in (0, 1, 2):
        log_completion(conn, gym, TODAY - timedelta(days=back), TODAY, source=Source.SCRIPT)
    calories = create_allowance(
        conn, fitness, "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2200, date(2024, 6, 1)
    )
    create_entry(conn, 550, Unit.CALORIES, TODAY, [calories], today=TODAY, source=Source.SCRIPT)
    return fitness


def test_a_seeded_area_reports_counts_highlights_and_its_best_streak(conn, client_factory):
    fitness = _seed_fitness(conn)
    client = client_factory(today=TODAY)

    row = _row(client, fitness)

    assert row["name"] == "Fitness"
    assert row["counts"] == {"goals": 2, "habits": 1, "allowances": 1}
    # (1821 - 1900) / (1750 - 1900) = 79/150 -> 53%; 2200 cap - 550 logged = 1650 left.
    assert row["highlights"] == [
        {"kind": "goal_progress", "name": "Body weight", "percent": 43},
        {
            "kind": "allowance_remaining", "name": "Calories", "direction": "cap",
            "period": "day", "unit": "CALORIES", "remaining": 1650,
        },
    ]
    assert row["best_streak"] == {"name": "Gym", "days": 3}


def test_a_dated_goal_is_a_highlight_when_nothing_else_competes(conn, client_factory):
    work = _area_id(conn, "Work")
    create_goal(conn, work, "Ship side project", GoalKind.DATED, target_date=TODAY + timedelta(days=30))
    client = client_factory(today=TODAY)

    assert _row(client, work)["highlights"] == [
        {"kind": "goal_due", "name": "Ship side project", "days_left": 30}
    ]


def test_an_empty_area_has_zero_counts_no_highlights_and_nothing_due_all_week(conn, client_factory):
    _seed_fitness(conn)
    leisure = _area_id(conn, "Leisure")
    client = client_factory(today=TODAY)

    row = _row(client, leisure)

    assert row["counts"] == {"goals": 0, "habits": 0, "allowances": 0}
    assert row["highlights"] == []
    assert row["best_streak"] is None
    assert [d["state"] for d in row["week"]] == ["nothing_due"] * 7


def test_unsorted_gets_no_row(conn, client_factory):
    unsorted = conn.execute("SELECT id FROM area WHERE is_unsorted = 1").fetchone()["id"]
    client = client_factory(today=TODAY)

    ids = {i["area_id"] for i in client.get("/areas/summary").json()["items"]}

    assert unsorted not in ids
    assert len(ids) == 6


def test_the_week_is_the_last_seven_days_ending_today_and_matches_the_area_scoped_mark(
    conn, client_factory
):
    fitness = _seed_fitness(conn)
    financial = _area_id(conn, "Financial")
    # A Financial miss must not leak into Fitness's week.
    create_habit(conn, financial, "Review budget", ScheduleKind.WEEKDAY_SET, date(2024, 6, 1), weekdays=EVERY_DAY)
    client = client_factory(today=TODAY)

    week = _row(client, fitness)["week"]

    days = [TODAY - timedelta(days=n) for n in range(6, -1, -1)]
    assert [d["date"] for d in week] == [d.isoformat() for d in days]
    assert [d["state"] for d in week] == [mark_for_day(conn, d, area_id=fitness).value for d in days]
    # Not vacuous: the week holds more than one verdict, and Fitness differs from the global mark.
    assert len({d["state"] for d in week}) > 1
    assert [d["state"] for d in week] != [mark_for_day(conn, d).value for d in days]


def test_with_everything_in_one_area_its_week_equals_the_global_heatmap(conn, client_factory):
    fitness = _seed_fitness(conn)
    client = client_factory(today=TODAY)

    week = _row(client, fitness)["week"]
    since = TODAY - timedelta(days=6)
    heatmap = client.get(
        "/widgets/heatmap", params={"since": since.isoformat(), "until": TODAY.isoformat()}
    ).json()["items"]

    assert week == heatmap
