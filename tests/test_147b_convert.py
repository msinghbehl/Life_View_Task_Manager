"""Ticket 147b D1 -- convert: an Open-ended Goal with no live Readings gains a
date and, optionally, a measure, in place (CONTEXT.md "Open-ended Goal").

The converted Goal keeps its id, links and history, and from then on is an
ordinary Dated Measured Goal to the Overdue scan, progress, Reviews and the
bot's Measured-Goal list. Amounts are scaled ints (LVTM-0007): 215.0 lb is 2150.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

import pytest

from bot_ops.classifier_prompt import load_context
from core.goal_overdue import list_overdue_goals
from core.goal_progress import LinkedKind, link_to_goal, linked_entity_ids
from core.goal_readings import add_reading, progress, void_reading
from core.goal_reviews import ReviewOutcome, is_stalled, log_review, reviews_for
from core.goals import GoalKind, MeasureKind, create_goal, delete_goal, get_goal
from core.goals_convert import convert_to_dated
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 12, 1)
END = date(2027, 4, 30)
WEIGHT = {"unit": Unit.POUNDS, "measure_kind": MeasureKind.LEVEL, "start_value": 2150, "target_value": 1850}


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _open_ended(conn: sqlite3.Connection, **measure: object) -> int:
    return create_goal(conn, _area(conn), "Outcome goal", GoalKind.OPEN_ENDED, **measure)


def test_converts_in_place_with_a_measure_and_clears_the_cadence(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn)
    convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    row = get_goal(conn, goal_id)
    assert (row["kind"], row["target_date"], row["review_cadence_days"]) == ("dated", "2027-04-30", None)
    assert (row["unit"], row["measure_kind"], row["start_value"], row["target_value"]) == (
        "POUNDS", "level", 2150, 1850,
    )


def test_converts_without_a_measure(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn)
    convert_to_dated(conn, goal_id, target_date=END, today=TODAY)
    row = get_goal(conn, goal_id)
    assert (row["kind"], row["measure_kind"], row["start_value"]) == ("dated", None, None)


def test_links_and_history_survive(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn)
    habit_id = create_habit(conn, _area(conn), "Lift", ScheduleKind.N_PER_WEEK, TODAY, n_per_week=3)
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    log_review(conn, goal_id, date(2026, 11, 20), ReviewOutcome.PROGRESS_LOGGED)
    convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    assert linked_entity_ids(conn, goal_id, LinkedKind.HABIT) == [habit_id]
    assert [r["outcome"] for r in reviews_for(conn, goal_id)] == ["progress_logged"]


def test_a_measured_open_ended_goal_with_no_readings_may_take_a_new_measure(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(
        conn, unit=Unit.MINUTES, measure_kind=MeasureKind.SUM, start_value=0, target_value=600,
    )
    convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    assert get_goal(conn, goal_id)["unit"] == "POUNDS"


def test_a_voided_reading_does_not_block_the_convert(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(
        conn, unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=2150, target_value=1850,
    )
    void_reading(conn, add_reading(conn, goal_id, 2140, TODAY, TODAY, source=Source.WEB))
    convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    assert get_goal(conn, goal_id)["kind"] == "dated"


# ---------------------------------------------------------------------------
# Refusals: each leaves the row exactly as it was
# ---------------------------------------------------------------------------


def _unchanged(conn: sqlite3.Connection, goal_id: int, before: sqlite3.Row) -> None:
    assert dict(get_goal(conn, goal_id)) == dict(before)


def test_refuses_a_dated_goal(conn: sqlite3.Connection) -> None:
    goal_id = create_goal(conn, _area(conn), "Dated", GoalKind.DATED, target_date=END)
    before = get_goal(conn, goal_id)
    with pytest.raises(ValueError, match="already Dated"):
        convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    _unchanged(conn, goal_id, before)


def test_refuses_a_goal_with_a_live_reading(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(
        conn, unit=Unit.POUNDS, measure_kind=MeasureKind.LEVEL, start_value=2150, target_value=1850,
    )
    add_reading(conn, goal_id, 2140, TODAY, TODAY, source=Source.WEB)
    before = get_goal(conn, goal_id)
    with pytest.raises(ValueError, match="Reading"):
        convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    _unchanged(conn, goal_id, before)


def test_refuses_a_soft_deleted_goal(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn)
    delete_goal(conn, goal_id)
    before = get_goal(conn, goal_id)
    with pytest.raises(ValueError, match="soft-deleted"):
        convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    _unchanged(conn, goal_id, before)


@pytest.mark.parametrize("column", ["achieved_at", "missed_at"])
def test_refuses_a_closed_goal(conn: sqlite3.Connection, column: str) -> None:
    goal_id = _open_ended(conn)
    # ⚠️ Ticket 161: `mark_*` refuse an Open-ended Goal, so close the row directly.
    conn.execute(f"UPDATE goal SET {column} = '2026-11-30' WHERE id = ?", (goal_id,))
    conn.commit()
    before = get_goal(conn, goal_id)
    with pytest.raises(ValueError, match="settled"):
        convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)
    _unchanged(conn, goal_id, before)


def test_refuses_a_past_target_date_but_allows_today(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn)
    before = get_goal(conn, goal_id)
    with pytest.raises(ValueError, match="past"):
        convert_to_dated(conn, goal_id, target_date=date(2026, 11, 30), today=TODAY, **WEIGHT)
    _unchanged(conn, goal_id, before)
    convert_to_dated(conn, goal_id, target_date=TODAY, today=TODAY, **WEIGHT)


@pytest.mark.parametrize(
    "measure",
    [
        {**WEIGHT, "target_value": 2150},
        {**WEIGHT, "start_value": None},
        {**WEIGHT, "unit": None},
        {**WEIGHT, "target_value": 1850.5},
    ],
    ids=["start-equals-target", "partial-start", "partial-unit", "float-target"],
)
def test_refuses_a_degenerate_measure(conn: sqlite3.Connection, measure: dict) -> None:
    goal_id = _open_ended(conn)
    before = get_goal(conn, goal_id)
    with pytest.raises((ValueError, TypeError)):
        convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **measure)
    _unchanged(conn, goal_id, before)


# ---------------------------------------------------------------------------
# Afterwards it is an ordinary Dated Measured Goal
# ---------------------------------------------------------------------------


def test_the_converted_goal_reads_as_dated_and_measured_everywhere(conn: sqlite3.Connection) -> None:
    goal_id = _open_ended(conn, review_cadence_days=7)
    two_reviews_missed = date.fromisoformat(get_goal(conn, goal_id)["created_at"][:10]) + timedelta(days=15)
    assert is_stalled(conn, goal_id, two_reviews_missed) is True
    convert_to_dated(conn, goal_id, target_date=END, today=TODAY, **WEIGHT)

    assert is_stalled(conn, goal_id, two_reviews_missed) is False
    add_reading(conn, goal_id, 2000, TODAY, TODAY, source=Source.WEB)
    assert progress(conn, goal_id, today=date(2026, 12, 9)) == Fraction(150, 300)
    assert list_overdue_goals(conn, END) == []
    assert [g.goal_id for g in list_overdue_goals(conn, date(2027, 5, 1))] == [goal_id]
    measured = load_context(conn).measured_goals
    assert [(g["id"], g["unit"], g["measure_kind"]) for g in measured] == [(goal_id, "POUNDS", "level")]
