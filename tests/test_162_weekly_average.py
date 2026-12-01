"""Ticket 162 -- a `level` Goal reads its weekly average (LVTM-0041).

Every fixture's daily Readings differ from their weekly mean, so a
latest-Reading regression moves the number. Amounts are scaled ints
(LVTM-0007): 208.0 lb is 2080.

Weeks are Pacific Monday-Sunday:
    W1  Mon 2026-11-23 .. Sun 11-29   2100 2080 2060   mean 2080
    W2  Mon 2026-11-30 .. Sun 12-06   2050 2070 2040   mean 2053.33 -> 2053
    W3  Mon 2026-12-07 .. Sun 12-13   2030 2010         mean 2020
"""
from __future__ import annotations

import ast
import sqlite3
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from bot_ops.execute import execute_operations
from bot_ops.operations import ReadingOperation
from core.goal_checkpoint_folds import checkpoint_folds
from core.goal_plan import plan_goal
from core.goal_readings import add_reading, current_value, progress, void_reading
from core.goal_weekly import (
    WeeklyReading,
    week_average,
    weekly_reading,
    weekly_series,
    week_so_far,
    verdict_reading,
)
from core.goals import GoalKind, MeasureKind, create_goal
from core.sources import Source
from core.units import Unit

ROOT = Path(__file__).resolve().parent.parent

W1 = [(date(2026, 11, 23), 2100), (date(2026, 11, 25), 2080), (date(2026, 11, 29), 2060)]
W2 = [(date(2026, 11, 30), 2050), (date(2026, 12, 2), 2070), (date(2026, 12, 4), 2040)]
W3 = [(date(2026, 12, 7), 2030), (date(2026, 12, 8), 2010)]


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _weight(conn: sqlite3.Connection, start: int = 2200, target: int = 1800) -> int:
    return create_goal(
        conn, _area(conn), "Weight goal", GoalKind.DATED, target_date=date(2027, 4, 30),
        unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=start, target_value=target,
    )


def _log(conn: sqlite3.Connection, goal_id: int, rows: list[tuple[date, int]]) -> list[int]:
    return [add_reading(conn, goal_id, amt, on, on, source=Source.WEB) for on, amt in rows]


@pytest.fixture
def goal(conn: sqlite3.Connection) -> int:
    goal_id = _weight(conn)
    _log(conn, goal_id, W1 + W2 + W3)
    return goal_id


# ---------------------------------------------------------------------------
# D1 -- the fold
# ---------------------------------------------------------------------------


def test_week_average_is_the_exact_mean_of_that_monday_week(conn: sqlite3.Connection, goal: int) -> None:
    assert week_average(conn, goal, date(2026, 11, 30)) == Fraction(2050 + 2070 + 2040, 3)
    assert week_average(conn, goal, date(2026, 11, 23)) == Fraction(2080)
    assert week_average(conn, goal, date(2026, 11, 16)) is None


def test_a_sunday_reading_belongs_to_the_week_it_closes(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn)
    _log(conn, goal_id, [(date(2026, 11, 29), 2000), (date(2026, 11, 30), 2200)])
    assert week_average(conn, goal_id, date(2026, 11, 23)) == Fraction(2000)
    assert week_average(conn, goal_id, date(2026, 11, 30)) == Fraction(2200)


def test_the_headline_is_the_last_completed_week_not_the_latest_reading(conn: sqlite3.Connection, goal: int) -> None:
    got = weekly_reading(conn, goal, on=date(2026, 12, 9))
    assert got == WeeklyReading(value=2053, week_start=date(2026, 11, 30), count=3, source="completed_week")
    assert current_value(conn, goal, today=date(2026, 12, 9)) == 2053
    assert current_value(conn, goal, today=date(2026, 12, 9)) != 2010


def test_a_sunday_is_still_inside_its_own_week_so_the_week_before_is_the_headline(
    conn: sqlite3.Connection, goal: int
) -> None:
    got = weekly_reading(conn, goal, on=date(2026, 12, 6))
    assert (got.week_start, got.value, got.source) == (date(2026, 11, 23), 2080, "completed_week")


def test_the_first_monday_after_a_week_promotes_it(conn: sqlite3.Connection, goal: int) -> None:
    got = weekly_reading(conn, goal, on=date(2026, 12, 7))
    assert (got.week_start, got.value) == (date(2026, 11, 30), 2053)


def test_readings_after_on_are_ignored(conn: sqlite3.Connection, goal: int) -> None:
    got = weekly_reading(conn, goal, on=date(2026, 12, 3))
    assert (got.week_start, got.value) == (date(2026, 11, 23), 2080)


def test_with_no_completed_week_it_falls_back_to_this_week_so_far(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn)
    _log(conn, goal_id, [(date(2026, 12, 7), 2030), (date(2026, 12, 8), 2010)])
    got = weekly_reading(conn, goal_id, on=date(2026, 12, 9))
    assert got == WeeklyReading(value=2020, week_start=date(2026, 12, 7), count=2, source="week_so_far")


def test_with_no_readings_it_is_the_start_value(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn)
    got = weekly_reading(conn, goal_id, on=date(2026, 12, 9))
    assert got == WeeklyReading(value=2200, week_start=None, count=0, source="start")
    assert current_value(conn, goal_id, today=date(2026, 12, 9)) == 2200


def test_an_empty_last_week_falls_back_to_the_latest_earlier_week_with_readings(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn)
    _log(conn, goal_id, W1)
    got = weekly_reading(conn, goal_id, on=date(2026, 12, 10))
    assert (got.week_start, got.value, got.source) == (date(2026, 11, 23), 2080, "completed_week")


def test_week_so_far_is_reported_beside_the_headline(conn: sqlite3.Connection, goal: int) -> None:
    so_far = week_so_far(conn, goal, on=date(2026, 12, 9))
    assert so_far == WeeklyReading(value=2020, week_start=date(2026, 12, 7), count=2, source="week_so_far")
    assert week_so_far(conn, goal, on=date(2026, 12, 15)) is None


def test_voiding_a_reading_moves_the_average(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn)
    ids = _log(conn, goal_id, W2)
    assert weekly_reading(conn, goal_id, on=date(2026, 12, 9)).value == 2053
    void_reading(conn, ids[0])
    assert weekly_reading(conn, goal_id, on=date(2026, 12, 9)).value == 2055


def test_rounding_is_half_up_at_the_edge(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn)
    _log(conn, goal_id, [(date(2026, 11, 30), 2000), (date(2026, 12, 1), 2001)])
    assert week_average(conn, goal_id, date(2026, 11, 30)) == Fraction(4001, 2)
    assert weekly_reading(conn, goal_id, on=date(2026, 12, 9)).value == 2001


def test_progress_follows_the_weekly_average(conn: sqlite3.Connection, goal: int) -> None:
    assert progress(conn, goal, today=date(2026, 12, 9)) == Fraction(2053 - 2200, 1800 - 2200)


def test_sum_goals_are_unchanged(conn: sqlite3.Connection) -> None:
    goal_id = create_goal(
        conn, _area(conn), "Pages", GoalKind.DATED, target_date=date(2027, 1, 1),
        unit=Unit.MINUTES, measure_kind=MeasureKind.SUM, start_value=0, target_value=1000,
    )
    _log(conn, goal_id, [(date(2026, 12, 7), 100), (date(2026, 12, 8), 50)])
    assert current_value(conn, goal_id, today=date(2026, 12, 9)) == 150


def test_the_weekly_series_lists_every_week_with_a_reading_oldest_first(conn: sqlite3.Connection, goal: int) -> None:
    assert [(w.week_start, w.value, w.count) for w in weekly_series(conn, goal)] == [
        (date(2026, 11, 23), 2080, 3), (date(2026, 11, 30), 2053, 3), (date(2026, 12, 7), 2020, 2),
    ]


# ---------------------------------------------------------------------------
# D1 -- the verdict
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("due", "week_start", "value"),
    [
        (date(2026, 12, 7), date(2026, 11, 30), 2053),   # a Monday: the week before
        (date(2026, 12, 9), date(2026, 11, 30), 2053),   # a Wednesday: the last week ended before it
        (date(2026, 12, 13), date(2026, 12, 7), 2020),   # a Sunday: that very week
    ],
    ids=["monday", "wednesday", "sunday"],
)
def test_the_verdict_is_the_last_completed_week_ending_on_or_before_the_due_date(
    conn: sqlite3.Connection, goal: int, due: date, week_start: date, value: int
) -> None:
    got = verdict_reading(conn, goal, due)
    assert got is not None and (got.week_start, got.value, got.source) == (week_start, value, "completed_week")


def test_a_due_date_before_any_completed_week_has_no_verdict(conn: sqlite3.Connection, goal: int) -> None:
    assert verdict_reading(conn, goal, date(2026, 11, 28)) is None


def test_a_week_that_has_not_completed_is_never_a_verdict_even_when_it_ends_by_the_due_date(
    conn: sqlite3.Connection, goal: int
) -> None:
    got = verdict_reading(conn, goal, date(2026, 12, 13), today=date(2026, 12, 9))
    assert got is not None and got.week_start == date(2026, 11, 30)


# ---------------------------------------------------------------------------
# D2 -- Checkpoints
# ---------------------------------------------------------------------------

DEC1 = date(2026, 12, 1)


def _planned(conn: sqlite3.Connection) -> int:
    goal_id = create_goal(conn, _area(conn), "Planned", GoalKind.OPEN_ENDED)
    plan_goal(
        conn, goal_id, today=DEC1, target_date=date(2027, 4, 30), start_value=2150, target_value=1850,
        weight_targets=[2090, 2030, 1970, 1910, 1850],
    )
    return goal_id


def _weights(conn: sqlite3.Connection, goal_id: int, today: date) -> list[dict]:
    return [c for c in checkpoint_folds(conn, goal_id, today)["checkpoints"] if c["kind"] == "weight"]


def test_a_checkpoint_verdict_uses_the_last_completed_week_ending_by_its_due_date(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    # Dec 31 2026 is a Thursday: the week Dec 21-27 judges it.
    rows = [(date(2026, 12, 21), 2080), (date(2026, 12, 23), 2100), (date(2026, 12, 27), 2090),
            (date(2026, 12, 29), 2010), (date(2026, 12, 31), 2000)]
    _log(conn, goal_id, rows)
    first = _weights(conn, goal_id, date(2027, 1, 5))[0]
    assert first["closing_value"] == 2090
    assert first["closing_week_start"] == "2026-12-21"
    assert first["verdict"] == "met"


def test_a_checkpoint_the_latest_reading_alone_would_have_met_is_missed(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    _log(conn, goal_id, [(date(2026, 12, 21), 2120), (date(2026, 12, 23), 2100), (date(2026, 12, 31), 2000)])
    first = _weights(conn, goal_id, date(2027, 1, 5))[0]
    assert (first["closing_value"], first["verdict"]) == (2110, "missed")


def test_behind_by_reads_the_line_at_the_sunday_of_the_weeks_average(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    _log(conn, goal_id, [(date(2026, 12, 7), 2140), (date(2026, 12, 9), 2120), (date(2026, 12, 15), 2000)])
    today = date(2026, 12, 16)
    first = _weights(conn, goal_id, today)[0]
    # current = week of Dec 7: mean of 2140, 2120 = 2130. Line 2150 -> 2090 over Dec 1..Dec 31 (30 days);
    # read at Sunday Dec 13 (12 days in) it is 2126; read at today (15 days in) it would be 2120.
    assert first["current_value"] == 2130
    assert first["expected_today"] == 2126
    assert first["behind_by"] == 2130 - 2126


def test_with_only_a_week_so_far_the_line_is_read_at_today(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)  # the plan's own weigh-in: 2150 on Dec 1
    _log(conn, goal_id, [(date(2026, 12, 2), 2140)])
    first = _weights(conn, goal_id, date(2026, 12, 3))[0]
    # No week has completed: current is the so-far mean (2150, 2140) = 2145; the
    # line (2150 -> 2090 over 30 days) read at today, 2 days in, is 2146.
    assert (first["current_value"], first["expected_today"], first["behind_by"]) == (2145, 2146, -1)


# ---------------------------------------------------------------------------
# D4 -- the bot's receipt
# ---------------------------------------------------------------------------


def test_the_reading_receipt_names_the_week_so_far_and_last_week(conn: sqlite3.Connection) -> None:
    goal_id = _weight(conn, start=3000, target=1800)
    _log(conn, goal_id, W2)
    today = date(2026, 12, 9)
    _log(conn, goal_id, [(date(2026, 12, 7), 2086)])
    op = ReadingOperation(goal_id=goal_id, amount=2092, occurred_on="2026-12-09")
    result = execute_operations(conn, [op], today)
    # this week: 2086, 2092 -> 2089; last week 2053 -> (2053-3000)/(1800-3000) = 78.9% -> 78
    assert result.receipts[0].text == "📈 Weight goal: 209.2 POUNDS logged · week so far 208.9 (2) · last week 205.3 (78% to target)"


def test_the_receipt_of_a_sum_goal_is_unchanged(conn: sqlite3.Connection) -> None:
    goal_id = create_goal(
        conn, _area(conn), "Minutes goal", GoalKind.DATED, target_date=date(2027, 1, 1),
        unit=Unit.MINUTES, measure_kind=MeasureKind.SUM, start_value=0, target_value=100,
    )
    op = ReadingOperation(goal_id=goal_id, amount=25, occurred_on="2026-12-09")
    text = execute_operations(conn, [op], date(2026, 12, 9)).receipts[0].text
    assert text.endswith("(25% to target)") and "week" not in text


# ---------------------------------------------------------------------------
# The guard: no `level` path reads the latest Reading
# ---------------------------------------------------------------------------


def test_nothing_reads_the_latest_reading_of_a_level_goal_any_more() -> None:
    needles = {"_latest_live_reading", "_closing_reading"}
    offenders = []
    for path in ROOT.glob("**/*.py"):
        rel = path.relative_to(ROOT)
        if rel.parts[0] in {"tests", ".venv", "node_modules", "web", "scripts"}:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            names = {getattr(node, "id", None), getattr(node, "attr", None), getattr(node, "name", None)}
            if names & needles:
                offenders.append(f"{rel}:{node.lineno}")
    assert offenders == []


# ---------------------------------------------------------------------------
# D5 -- the API
# ---------------------------------------------------------------------------


def test_the_measure_chart_carries_the_weekly_fields_for_a_level_goal(conn: sqlite3.Connection, goal: int, client_factory) -> None:
    client = client_factory(today=date(2026, 12, 9))
    item = client.get("/widgets/measure-chart", params={"all_areas": True}).json()["items"][0]
    assert item["current_value"] == 2053
    assert (item["current_week_start"], item["current_source"]) == ("2026-11-30", "completed_week")
    assert item["week_so_far"] == {"value": 2020, "count": 2}
    assert item["weekly"] == [
        {"week_start": "2026-11-23", "value": 2080, "count": 3},
        {"week_start": "2026-11-30", "value": 2053, "count": 3},
        {"week_start": "2026-12-07", "value": 2020, "count": 2},
    ]
    assert len(item["readings"]) == 8
    assert item["progress"] == {"numerator": 147, "denominator": 400}


def test_goal_progress_carries_the_same_weekly_fields(conn: sqlite3.Connection, goal: int, client_factory) -> None:
    client = client_factory(today=date(2026, 12, 9))
    item = client.get("/widgets/goal-progress", params={"all_areas": True}).json()["items"][0]
    assert (item["current_week_start"], item["current_source"]) == ("2026-11-30", "completed_week")
    assert item["fraction"] == {"numerator": 147, "denominator": 400}
    assert item["week_so_far"] == {"value": 2020, "count": 2}


def test_a_sum_goal_has_no_weekly_fields(conn: sqlite3.Connection, client_factory) -> None:
    create_goal(
        conn, _area(conn), "Minutes goal", GoalKind.DATED, target_date=date(2027, 1, 1),
        unit=Unit.MINUTES, measure_kind=MeasureKind.SUM, start_value=0, target_value=100,
    )
    item = client_factory(today=date(2026, 12, 9)).get(
        "/widgets/measure-chart", params={"all_areas": True}
    ).json()["items"][0]
    assert (item["current_source"], item["week_so_far"], item["weekly"]) == (None, None, [])


def test_the_checkpoints_route_names_the_week_a_verdict_used(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _planned(conn)
    _log(conn, goal_id, [(date(2026, 12, 22), 2090)])
    body = client_factory(today=date(2027, 1, 5)).get(f"/goals/{goal_id}/checkpoints").json()
    weight = next(c for c in body["checkpoints"] if c["kind"] == "weight")
    assert (weight["closing_value"], weight["closing_week_start"]) == (2090, "2026-12-21")
