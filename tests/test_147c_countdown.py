"""Ticket 147c D2/D3/D5 -- which Goal counts down, and what its state says.

The gym Habit is 3 per week, anchored on a Monday (2026-10-26), so its weeks
run Monday to Sunday. Amounts are scaled ints (LVTM-0007): 215.0 lb is 2150.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.countdown import countdown_goal, countdown_level, countdown_state
from core.entries import create_entry
from core.goal_plan import plan_goal
from core.goal_progress import LinkedKind, link_to_goal
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal, mark_achieved, mark_missed
from core.goals_edit import edit_goal
from core.habit_log import add_pause, log_completion
from core.habits import ScheduleKind, create_habit, delete_habit
from core.sources import Source
from core.units import Unit

NOV11 = date(2026, 11, 11)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _goal(conn: sqlite3.Connection, target: date, *, on: bool = True, measured: bool = False) -> int:
    measure = (
        {"unit": Unit.POUNDS, "measure_kind": MeasureKind.LEVEL, "start_value": 2150, "target_value": 2000}
        if measured else {}
    )
    goal_id = create_goal(conn, _area(conn), "Dated goal", GoalKind.DATED, target_date=target, **measure)
    conn.execute("UPDATE goal SET created_at = '2026-10-01T12:00:00.000Z' WHERE id = ?", (goal_id,))
    conn.commit()
    if on:
        edit_goal(conn, goal_id, countdown=True)
    return goal_id


def _gym(conn: sqlite3.Connection, goal_id: int | None = None) -> int:
    habit_id = create_habit(conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2026, 10, 26), n_per_week=3)
    if goal_id is not None:
        link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    return habit_id


def _tick(conn: sqlite3.Connection, habit_id: int, *days: date) -> None:
    for day in days:
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)


# ---------------------------------------------------------------------------
# D2 -- which Goal
# ---------------------------------------------------------------------------


def test_no_goal_switched_on_means_no_countdown(conn: sqlite3.Connection) -> None:
    _goal(conn, date(2026, 12, 7), on=False)
    assert countdown_goal(conn, NOV11) is None
    assert countdown_state(conn, NOV11) is None


def test_the_soonest_switched_on_goal_wins_and_a_tie_goes_to_the_lower_id(conn: sqlite3.Connection) -> None:
    later = _goal(conn, date(2027, 4, 30))
    first = _goal(conn, date(2026, 12, 7))
    _goal(conn, date(2026, 12, 7))
    _goal(conn, date(2026, 11, 20), on=False)
    assert countdown_goal(conn, NOV11)["id"] == first
    assert later != first


@pytest.mark.parametrize("settle", ["achieved", "missed", "overdue", "deleted"])
def test_a_settled_overdue_or_deleted_goal_is_skipped(conn: sqlite3.Connection, settle: str) -> None:
    skipped = _goal(conn, date(2026, 11, 10) if settle == "overdue" else date(2026, 11, 20))
    chosen = _goal(conn, date(2026, 12, 7))
    if settle == "achieved":
        mark_achieved(conn, skipped, NOV11)
    elif settle == "missed":
        mark_missed(conn, skipped, NOV11)
    elif settle == "deleted":
        conn.execute("UPDATE goal SET deleted_at = '2026-11-11T00:00:00Z' WHERE id = ?", (skipped,))
        conn.commit()
    assert countdown_goal(conn, NOV11)["id"] == chosen


def test_a_goal_due_today_still_counts_down_with_zero_days_left(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, NOV11)
    state = countdown_state(conn, NOV11)
    assert (state["goal"]["id"], state["days_left"], state["checkpoint"]) == (goal_id, 0, None)


# ---------------------------------------------------------------------------
# D3 -- the state
# ---------------------------------------------------------------------------


def test_days_left_and_the_weight_line_of_a_goal_without_checkpoints(conn: sqlite3.Connection) -> None:
    # 2150 on Oct 1 to 2000 on Dec 10 is 70 days; Nov 5 is halfway: 2075.
    goal_id = _goal(conn, date(2026, 12, 10), measured=True)
    add_reading(conn, goal_id, 2076, date(2026, 11, 5), date(2026, 11, 5), source=Source.WEB)
    state = countdown_state(conn, date(2026, 11, 5))
    assert state["days_left"] == 35
    assert state["weight"] == {
        "from_value": 2150, "target_value": 2000, "current_value": 2076, "expected_today": 2075,
        "behind_by": 1, "unit": "POUNDS", "current_week_start": "2026-11-02", "current_source": "week_so_far",
    }


def test_the_goal_line_reads_the_last_weeks_mean_at_that_weeks_sunday(conn: sqlite3.Connection) -> None:
    # Oct 1 -> Dec 10 is 70 days, 150 units: 15/7 a day. Last week (Nov 2-8)
    # averaged 2080; its line is read at Sunday Nov 8 (38 days in): 2069, not
    # at Nov 11 (41 days in): 2062. The newest weigh-in, 2000, moves nothing.
    goal_id = _goal(conn, date(2026, 12, 10), measured=True)
    for day, amount in ((date(2026, 11, 3), 2090), (date(2026, 11, 6), 2070), (date(2026, 11, 10), 2000)):
        add_reading(conn, goal_id, amount, day, day, source=Source.WEB)
    weight = countdown_state(conn, NOV11)["weight"]
    assert (weight["current_value"], weight["expected_today"], weight["behind_by"]) == (2080, 2069, 11)
    assert (weight["current_week_start"], weight["current_source"]) == ("2026-11-02", "completed_week")


def test_an_unmeasured_goal_has_no_weight_line(conn: sqlite3.Connection) -> None:
    _goal(conn, date(2026, 12, 7))
    assert countdown_state(conn, NOV11)["weight"] is None


def _planned(conn: sqlite3.Connection) -> int:
    goal_id = create_goal(conn, _area(conn), "Outcome goal", GoalKind.OPEN_ENDED)
    plan_goal(
        conn, goal_id, today=date(2026, 12, 1), target_date=date(2027, 4, 30), start_value=2150,
        target_value=1850, weight_targets=[2090, 2030, 1970, 1910, 1850],
    )
    edit_goal(conn, goal_id, countdown=True)
    return goal_id


def test_a_planned_goal_leads_with_its_current_checkpoint(conn: sqlite3.Connection) -> None:
    _planned(conn)
    state = countdown_state(conn, date(2026, 12, 11))
    assert state["days_left"] == 20
    assert state["checkpoint"] == {"due_on": "2026-12-31", "weight_target": 2090, "strength_verdict": "in_progress"}
    # 2150 on Dec 1 to 2090 on Dec 31, read at Sunday Dec 6 (the plan's weigh-in week): 2140.
    assert state["weight"] == {
        "from_value": 2150, "target_value": 2090, "current_value": 2150, "expected_today": 2140,
        "behind_by": 10, "unit": "POUNDS", "current_week_start": "2026-11-30", "current_source": "completed_week",
    }
    state = countdown_state(conn, date(2027, 1, 1))
    assert (state["days_left"], state["checkpoint"]["due_on"], state["weight"]["from_value"]) == (
        30, "2027-01-31", 2090,
    )


def test_the_gym_week_line(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    habit_id = _gym(conn, goal_id)
    _tick(conn, habit_id, date(2026, 11, 9))
    (line,) = countdown_state(conn, NOV11)["habits"]
    assert line == {
        "habit_id": habit_id, "cadence": "week", "done": 1, "required": 3, "paused": False,
        "period_end": "2026-11-15", "days_left": 5, "slack": 3,
    }


def test_an_unscheduled_day_has_nothing_due_and_no_slack(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    habit_id = create_habit(conn, _area(conn), "Monday only", ScheduleKind.WEEKDAY_SET, date(2026, 10, 26), weekdays=[0])
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    (line,) = countdown_state(conn, NOV11)["habits"]
    assert (line["required"], line["days_left"], line["slack"]) == (0, None, None)


def test_absorbs_exactly_the_live_rows_it_shows(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    gym = _gym(conn, goal_id)
    gone = _gym(conn, goal_id)
    delete_habit(conn, gone)
    _gym(conn)
    cap = create_allowance(conn, _area(conn), "Cap", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2000, date(2026, 10, 1))
    future = create_allowance(conn, _area(conn), "Later", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 2000, date(2026, 12, 1))
    for allowance_id in (cap, future):
        link_to_goal(conn, goal_id, LinkedKind.ALLOWANCE, allowance_id)
    state = countdown_state(conn, NOV11)
    assert (state["habit_ids"], state["allowance_ids"]) == ([gym], [cap])
    assert [line["allowance_id"] for line in state["eating"]] == [cap]


def _allowance(conn: sqlite3.Connection, goal_id: int, direction: Direction, period: AllowancePeriod) -> int:
    allowance_id = create_allowance(conn, _area(conn), "Food", direction, period, Unit.CALORIES, 2000, date(2026, 10, 1))
    link_to_goal(conn, goal_id, LinkedKind.ALLOWANCE, allowance_id)
    return allowance_id


def _eat(conn: sqlite3.Connection, allowance_id: int, amount: int, on: date) -> None:
    create_entry(conn, amount, Unit.CALORIES, on, [allowance_id], on, source=Source.SCRIPT)


@pytest.mark.parametrize(
    ("direction", "eaten", "verdict"),
    [
        (Direction.CAP, 2100, "breach"), (Direction.CAP, 2000, "met"),
        (Direction.FLOOR, 1999, "short"), (Direction.FLOOR, 2000, "met"),
    ],
    ids=["cap-breach", "cap-met", "floor-short", "floor-met"],
)
def test_eating_reads_yesterdays_verdict_and_todays_gauge(
    conn: sqlite3.Connection, direction: Direction, eaten: int, verdict: str,
) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    allowance_id = _allowance(conn, goal_id, direction, AllowancePeriod.DAY)
    _eat(conn, allowance_id, eaten, NOV11 - timedelta(days=1))
    _eat(conn, allowance_id, 500, NOV11)
    (line,) = countdown_state(conn, NOV11)["eating"]
    assert line == {
        "allowance_id": allowance_id, "direction": direction.value, "period": "day", "unit": "CALORIES",
        "yesterday": verdict, "remaining": 1500, "bound": 2000, "breached": False,
    }


def test_a_week_still_running_has_no_verdict_yesterday(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    allowance_id = _allowance(conn, goal_id, Direction.CAP, AllowancePeriod.WEEK)
    _eat(conn, allowance_id, 2500, NOV11 - timedelta(days=1))
    (line,) = countdown_state(conn, NOV11)["eating"]
    assert (line["yesterday"], line["remaining"], line["breached"]) == (None, -500, True)


def test_eating_never_moves_the_level(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    allowance_id = _allowance(conn, goal_id, Direction.CAP, AllowancePeriod.DAY)
    assert countdown_level(countdown_state(conn, NOV11)) == "on_pace"
    _eat(conn, allowance_id, 9000, NOV11 - timedelta(days=1))
    _eat(conn, allowance_id, 9000, NOV11)
    state = countdown_state(conn, NOV11)
    assert (state["eating"][0]["yesterday"], state["eating"][0]["breached"]) == ("breach", True)
    assert countdown_level(state) == "on_pace"


def test_a_paused_week_neither_misses_nor_risks(conn: sqlite3.Connection) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    habit_id = _gym(conn, goal_id)
    saturday = date(2026, 11, 14)
    assert countdown_level(countdown_state(conn, saturday)) == "missed"
    add_pause(conn, habit_id, saturday, saturday, saturday, source=Source.SCRIPT)
    (line,) = countdown_state(conn, saturday)["habits"]
    assert (line["paused"], line["slack"]) == (True, -1)
    assert countdown_level(countdown_state(conn, saturday)) == "on_pace"


# ---------------------------------------------------------------------------
# D5 -- the route
# ---------------------------------------------------------------------------


def test_the_route_answers_null_with_no_countdown(conn: sqlite3.Connection, client_factory) -> None:
    response = client_factory(NOV11).get("/countdown")
    assert (response.status_code, response.json()) == (200, None)


def test_the_route_answers_the_state_its_level_and_its_ids(conn: sqlite3.Connection, client_factory) -> None:
    goal_id = _goal(conn, date(2026, 12, 7))
    habit_id = _gym(conn, goal_id)
    body = client_factory(NOV11).get("/countdown").json()
    assert (body["goal"]["id"], body["days_left"], body["level"], body["habit_ids"]) == (
        goal_id, 26, "on_pace", [habit_id],
    )
    saturday = client_factory(NOV11).get("/countdown", params={"today": "2026-11-14"}).json()
    assert (saturday["today"], saturday["days_left"], saturday["level"]) == ("2026-11-14", 23, "missed")
