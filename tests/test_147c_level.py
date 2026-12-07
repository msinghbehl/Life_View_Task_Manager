"""Ticket 147c D3/D4 -- the Gains due list and the Countdown's level.

Each rule is tested at its boundary: slack -1/0/1, behind_by 0 vs 1, a lift
due on the gym week's last day vs the day after. Loads are scaled ints: 100 lb
is 1000. The gym week runs Monday to Sunday (anchored 2026-10-26).
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.countdown import countdown_level, countdown_state
from core.goal_plan import plan_goal
from core.goal_progress import LinkedKind, link_to_goal
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.goals_edit import edit_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.training.programs import create_card, create_program
from core.training.session_log import log_set, session_detail
from core.training.sessions import finish_session, open_session
from core.training.slots import create_slot
from core.units import Unit

MON, SAT = date(2026, 11, 9), date(2026, 11, 14)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _goal(conn: sqlite3.Connection, **measure: object) -> int:
    goal_id = create_goal(conn, _area(conn), "Dated goal", GoalKind.DATED, target_date=date(2026, 12, 10), **measure)
    conn.execute("UPDATE goal SET created_at = '2026-10-01T12:00:00.000Z' WHERE id = ?", (goal_id,))
    conn.commit()
    edit_goal(conn, goal_id, countdown=True)
    return goal_id


def _gym(conn: sqlite3.Connection, goal_id: int) -> int:
    habit_id = create_habit(conn, _area(conn), "Gym", ScheduleKind.N_PER_WEEK, date(2026, 10, 26), n_per_week=3)
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    return habit_id


def _tick(conn: sqlite3.Connection, habit_id: int, *days: date) -> None:
    for day in days:
        log_completion(conn, habit_id, day, day, source=Source.SCRIPT)


def _exercise(conn: sqlite3.Connection, slug: str) -> int:
    cursor = conn.execute(
        "INSERT INTO exercise (slug, name, equipment, level, cues_json, images_json) "
        "VALUES (?, ?, 'barbell', 'beginner', '[]', '[]')",
        (slug, slug.title()),
    )
    conn.commit()
    return cursor.lastrowid


def _program(conn: sqlite3.Connection, habit_id: int, *exercise_ids: int) -> int:
    program_id = create_program(conn, _area(conn), "P147c", today=date(2020, 1, 1), habit_id=habit_id)
    card_id = create_card(conn, program_id, "Card A")
    for i, exercise_id in enumerate(exercise_ids, start=1):
        create_slot(conn, card_id, exercise_id, i, 8, 10, 0)
    return program_id


def _session(conn: sqlite3.Connection, program_id: int, on: date, sets: dict[int, tuple[int, int]]) -> None:
    session_id = open_session(conn, program_id, on, source=Source.SCRIPT)
    for exercise in session_detail(conn, session_id)["exercises"]:
        prescribed = exercise["prescribed_set"]
        if prescribed["exercise_id"] in sets:
            load, reps = sets[prescribed["exercise_id"]]
            log_set(conn, session_id, prescribed["id"], reps, load, source=Source.SCRIPT)
    finish_session(conn, session_id, today=on)


def _state(**overrides: object) -> dict:
    """A synthetic on-pace state, for the level's rules alone."""
    state: dict = {
        "habits": [{"slack": 1, "paused": False}],
        "gains_due": {"through": "2026-11-15", "lifts": []},
        "checkpoint": {"due_on": "2026-12-31", "weight_target": 2090, "strength_verdict": "in_progress"},
        "weight": {"behind_by": 0},
        "eating": [{"yesterday": "breach", "breached": True}],
    }
    return {**state, **overrides}


# ---------------------------------------------------------------------------
# The level's rules, at their boundaries
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("slack", "level"), [(-1, "missed"), (0, "at_risk"), (1, "on_pace")])
def test_slack_boundary(slack: int, level: str) -> None:
    assert countdown_level(_state(habits=[{"slack": slack, "paused": False}])) == level


@pytest.mark.parametrize(("cadence", "level"), [("day", "on_pace"), ("week", "at_risk")])
def test_no_spare_day_is_a_risk_only_in_a_multi_day_period(cadence: str, level: str) -> None:
    """A daily Habit not yet done today has slack 0 every morning; that is
    today's task, not a risk, or the 06:00 Countdown would read at risk daily.
    A week with one session left and one day left is a real risk."""
    habits = [{"cadence": cadence, "slack": 0, "paused": False}]
    assert countdown_level(_state(habits=habits)) == level


@pytest.mark.parametrize(("behind_by", "level"), [(-5, "on_pace"), (0, "on_pace"), (1, "at_risk")])
def test_behind_by_boundary(behind_by: int, level: str) -> None:
    assert countdown_level(_state(weight={"behind_by": behind_by})) == level


def test_a_listed_lift_is_at_risk_and_a_missed_one_is_missed() -> None:
    due = {"due_on": "2026-11-15", "missed": False}
    assert countdown_level(_state(gains_due={"through": "2026-11-15", "lifts": [due]})) == "at_risk"
    missed = {"due_on": "2026-11-10", "missed": True}
    assert countdown_level(_state(gains_due={"through": "2026-11-15", "lifts": [due, missed]})) == "missed"


def test_a_missed_strength_checkpoint_is_missed() -> None:
    checkpoint = {"due_on": "2026-12-31", "weight_target": 2090, "strength_verdict": "missed"}
    assert countdown_level(_state(checkpoint=checkpoint)) == "missed"


def test_nothing_to_read_is_on_pace() -> None:
    assert countdown_level(_state(habits=[], gains_due=None, checkpoint=None, weight=None, eating=[])) == "on_pace"


@pytest.mark.parametrize("eating", [[], [{"yesterday": "met", "breached": False}], [{"yesterday": "breach", "breached": True}]])
def test_eating_is_not_read_by_the_level(eating: list) -> None:
    assert countdown_level(_state(eating=eating)) == "on_pace"


# ---------------------------------------------------------------------------
# The same rules over real folds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("done", "level"), [(0, "missed"), (1, "at_risk"), (2, "on_pace")])
def test_the_gym_weeks_slack_on_a_saturday(conn: sqlite3.Connection, done: int, level: str) -> None:
    goal_id = _goal(conn)
    habit_id = _gym(conn, goal_id)
    _tick(conn, habit_id, *[MON.replace(day=9 + i) for i in range(done)])
    state = countdown_state(conn, SAT)
    assert state["habits"][0]["slack"] == done - 1
    assert countdown_level(state) == level


@pytest.mark.parametrize(("reading", "level"), [(2075, "on_pace"), (2076, "at_risk")])
def test_behind_the_goals_own_line(conn: sqlite3.Connection, reading: int, level: str) -> None:
    goal_id = _goal(conn, unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=2150, target_value=2000)
    nov5 = date(2026, 11, 5)
    add_reading(conn, goal_id, reading, nov5, nov5, source=Source.WEB)
    assert countdown_level(countdown_state(conn, nov5)) == level


@pytest.fixture
def lifts(conn: sqlite3.Connection) -> dict[str, int]:
    """Three lifts first logged on three days: 147a makes each due 14 days on."""
    goal_id = _goal(conn)
    habit_id = _gym(conn, goal_id)
    _tick(conn, habit_id, date(2026, 11, 9), date(2026, 11, 10), date(2026, 11, 11))
    ids = {slug: _exercise(conn, slug) for slug in ("squat", "bench", "row")}
    program_id = _program(conn, habit_id, *ids.values())
    _session(conn, program_id, date(2026, 10, 27), {ids["row"]: (1000, 10)})
    _session(conn, program_id, date(2026, 11, 1), {ids["squat"]: (1000, 10)})
    _session(conn, program_id, date(2026, 11, 2), {ids["bench"]: (1000, 10)})
    return ids


def _listed(state: dict) -> list[tuple[str, str, bool]]:
    return [(lift["name"], lift["due_on"], lift["missed"]) for lift in state["gains_due"]["lifts"]]


def test_gains_due_lists_through_the_gym_weeks_last_day_not_the_day_after(conn, lifts) -> None:
    # The week ends Sunday Nov 15: Squat is due that day, Bench the day after.
    state = countdown_state(conn, MON)
    assert state["gains_due"]["through"] == "2026-11-15"
    assert _listed(state) == [("Row", "2026-11-10", False), ("Squat", "2026-11-15", False)]
    assert countdown_level(state) == "at_risk"


def test_a_missed_lift_is_listed_first_and_misses_the_countdown(conn, lifts) -> None:
    state = countdown_state(conn, date(2026, 11, 11))
    assert _listed(state) == [("Row", "2026-11-10", True), ("Squat", "2026-11-15", False)]
    assert countdown_level(state) == "missed"


def test_the_next_weeks_lifts_wait_for_the_next_week(conn, lifts) -> None:
    state = countdown_state(conn, date(2026, 11, 16))
    assert state["gains_due"]["through"] == "2026-11-22"
    assert [name for name, _, _ in _listed(state)] == ["Row", "Squat", "Bench"]


def test_a_goal_no_gym_habit_serves_has_no_gains_due(conn: sqlite3.Connection, lifts) -> None:
    other = create_goal(conn, _area(conn), "Sooner goal", GoalKind.DATED, target_date=date(2026, 12, 1))
    edit_goal(conn, other, countdown=True)
    state = countdown_state(conn, MON)
    assert (state["goal"]["id"], state["gains_due"]) == (other, None)


# ---------------------------------------------------------------------------
# A current strength Checkpoint: its window due dates rule (147b)
# ---------------------------------------------------------------------------


def _planned_with_gym(conn: sqlite3.Connection) -> tuple[int, int, int]:
    goal_id = create_goal(conn, _area(conn), "Outcome goal", GoalKind.OPEN_ENDED)
    habit_id = _gym(conn, goal_id)
    exercise_id = _exercise(conn, "squat")
    program_id = _program(conn, habit_id, exercise_id)
    plan_goal(
        conn, goal_id, today=date(2026, 12, 1), target_date=date(2027, 4, 30), start_value=2150,
        target_value=1850, weight_targets=[2090, 2030, 1970, 1910, 1850],
    )
    edit_goal(conn, goal_id, countdown=True)
    return goal_id, habit_id, program_id


def test_a_lift_overdue_before_the_month_gets_its_window_due_date(conn: sqlite3.Connection) -> None:
    goal_id, habit_id, program_id = _planned_with_gym(conn)
    # Logged Nov 20 with no Gain since: 147a says due Dec 4, the month says Dec 15.
    _session(conn, program_id, date(2026, 11, 20), _first(conn, program_id))
    _tick(conn, habit_id, date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9))
    # The plan's 2150 (Dec 1) and this 2050 average 2100 for the week of Nov 30, ahead of the
    # line's 2140 at that week's Sunday.
    add_reading(conn, goal_id, 2050, date(2026, 12, 3), date(2026, 12, 3), source=Source.WEB)
    thursday = countdown_state(conn, date(2026, 12, 10))
    assert (thursday["gains_due"]["through"], thursday["gains_due"]["lifts"]) == ("2026-12-13", [])
    assert countdown_level(thursday) == "on_pace"
    _tick(conn, habit_id, date(2026, 12, 14), date(2026, 12, 15))
    monday = countdown_state(conn, date(2026, 12, 14))
    assert _listed(monday) == [("Squat", "2026-12-15", False)]
    assert countdown_level(monday) == "at_risk"


def _first(conn: sqlite3.Connection, program_id: int) -> dict[int, tuple[int, int]]:
    exercise_id = conn.execute("SELECT id FROM exercise WHERE slug = 'squat'").fetchone()[0]
    return {exercise_id: (1000, 10)}


def test_a_missed_strength_month_stays_missed_after_a_gain(conn: sqlite3.Connection) -> None:
    goal_id, habit_id, program_id = _planned_with_gym(conn)
    squat = _first(conn, program_id)
    exercise_id = next(iter(squat))
    # Gain Dec 2, due Dec 16, missed from Dec 17, a Gain on Dec 24.
    for on, reps in ((date(2026, 11, 20), 10), (date(2026, 12, 2), 11), (date(2026, 12, 9), 11),
                     (date(2026, 12, 20), 11), (date(2026, 12, 24), 12)):
        _session(conn, program_id, on, {exercise_id: (1000, reps)})
    _tick(conn, habit_id, date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 24))
    add_reading(conn, goal_id, 2000, date(2026, 12, 3), date(2026, 12, 3), source=Source.WEB)
    state = countdown_state(conn, date(2026, 12, 26))
    assert state["checkpoint"]["strength_verdict"] == "missed"
    assert (state["gains_due"]["lifts"], state["habits"][0]["slack"], state["weight"]["behind_by"] <= 0) == (
        [], 2, True,
    )
    assert countdown_level(state) == "missed"
