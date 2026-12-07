"""Ticket 173: system lines. An Area is created, renamed or merged, and an XP
base rate is set, through the Change set gate. A merge names everything it
re-files; an XP rate names every entity it re-prices and what the last 30
days would have earned at the new rate, computed on a throwaway copy that
never becomes the applied row."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.areas import get_area
from core.change_sets.approve import Applied, approve_change_set
from core.change_sets.context import agent_context
from core.change_sets.store import ChangeSetRefused, ProposedLine, get_change_set, propose_change_set
from core.economy.fold import growth
from core.economy.xp_rates import XpEvent, set_xp_rate
from core.goals import GoalKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.items import Kind, create_item
from core.sources import Source
from core.training.programs import create_program
from core.units import Unit

TODAY = date(2026, 12, 7)
TOMORROW = TODAY + timedelta(days=1)
WINDOW_START = TODAY - timedelta(days=29)
WORK, CAREER, UNSORTED = 3, 4, 7
EVERY_DAY = (0, 1, 2, 3, 4, 5, 6)


def line(kind: str, payload: dict) -> ProposedLine:
    return ProposedLine(kind, payload, "you said: 'make the licence Habits worth more'", "chat")


def apply_set(conn: sqlite3.Connection, lines: list[ProposedLine]) -> list[str]:
    set_id = propose_change_set(conn, "System", lines, TODAY)
    shown = [stored.shown_impact for stored in get_change_set(conn, set_id).lines]
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied(tuple(range(1, len(lines) + 1)))
    return shown


def refusal(conn: sqlite3.Connection, lines: list[ProposedLine]) -> str:
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "System", lines, TODAY)
    assert conn.execute("SELECT COUNT(*) FROM change_set").fetchone()[0] == 0
    return str(refused.value)


def test_area_create_is_referenceable_by_a_later_create(conn):
    shown = apply_set(conn, [
        line("area_create", {"label": "Driving", "description": "Lessons and the licence test"}),
        line("habit_create", {"area_id": {"line": 1}, "name": "Practice", "schedule_kind": "weekday_set",
                              "weekdays": [5]}),
    ])
    assert shown[0] == 'New Area "Driving": Lessons and the licence test.'
    area = conn.execute("SELECT * FROM area_live WHERE label = 'Driving'").fetchone()
    habit = conn.execute("SELECT * FROM habit_live WHERE name = 'Practice'").fetchone()
    assert habit["area_id"] == area["id"]


def test_area_rename(conn):
    assert apply_set(conn, [line("area_rename", {"area_id": CAREER, "label": "Profession"})]) == [
        'Area "Career" → "Profession".'
    ]
    assert get_area(conn, CAREER)["label"] == "Profession"


def test_a_rename_that_changes_nothing_is_refused(conn):
    assert "changes nothing" in refusal(conn, [line("area_rename", {"area_id": CAREER, "label": "Career"})])


@pytest.fixture
def career(conn: sqlite3.Connection) -> None:
    """Career holds 2 Tasks, 1 Note, 1 Habit, 1 Allowance, 1 Goal, 1 Program
    and 1 row of a table no noun names."""
    for body in ("Update CV", "Email mentor"):
        create_item(conn, Kind.TASK, body, CAREER, None, source=Source.BOT, today=TODAY)
    create_item(conn, Kind.NOTE, "Recruiter liked the portfolio", CAREER, None, source=Source.BOT, today=TODAY)
    create_habit(conn, CAREER, "Read a paper", ScheduleKind.WEEKDAY_SET, TODAY, weekdays=(0,))
    create_allowance(conn, CAREER, "Courses", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, 100, TODAY)
    create_goal(conn, CAREER, "Promotion", GoalKind.DATED, target_date=date(2027, 6, 1))
    create_program(conn, CAREER, "Desk stretches", today=TODAY)
    conn.execute("CREATE TABLE gadget (id INTEGER PRIMARY KEY AUTOINCREMENT, area_id INTEGER)")
    conn.execute("INSERT INTO gadget (area_id) VALUES (?)", (CAREER,))
    conn.commit()


def test_merge_names_every_thing_it_re_files(conn, career):
    shown = apply_set(conn, [line("area_merge", {"area_id": CAREER, "into_area_id": WORK})])
    assert shown == [
        'Merges "Career" into "Work": re-files 2 Tasks, 1 Note, 1 Habit, 1 Allowance, 1 Goal, '
        "1 Program, 1 gadget and their history."
    ]
    assert get_area(conn, CAREER)["deleted_at"] is not None
    for table in ("item", "habit", "allowance", "goal", "program", "gadget"):
        assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE area_id = ?", (CAREER,)).fetchone()[0] == 0


@pytest.mark.parametrize("into", [UNSORTED, CAREER])
def test_merge_into_unsorted_or_itself_is_refused(conn, into):
    refused = refusal(conn, [line("area_merge", {"area_id": CAREER, "into_area_id": into})])
    assert "Unsorted" in refused or "itself" in refused
    assert get_area(conn, CAREER)["deleted_at"] is None


@pytest.fixture
def habits(conn: sqlite3.Connection) -> list[int]:
    """Three daily Habits, one of them done every day of the last 30."""
    ids = [create_habit(conn, 1, name, ScheduleKind.WEEKDAY_SET, date(2026, 10, 1), weekdays=EVERY_DAY)
           for name in ("Stretch", "Walk", "Floss")]
    for offset in range(30):
        log_completion(conn, ids[0], TODAY - timedelta(days=offset), TODAY, source=Source.BOT)
    return ids


def hypothetical_delta(conn: sqlite3.Connection, xp: int) -> int:
    """The 30-day figure, folded independently on a hand-built copy."""
    copy = sqlite3.connect(":memory:")
    copy.row_factory = conn.row_factory
    conn.backup(copy)
    set_xp_rate(copy, XpEvent.HABIT_COMPLETION, xp, WINDOW_START)
    delta = growth(copy, WINDOW_START, TODAY, TODAY) - growth(conn, WINDOW_START, TODAY, TODAY)
    copy.close()
    return delta


def test_xp_rate_names_every_entity_and_the_30_day_delta(conn, habits):
    delta = hypothetical_delta(conn, 15)
    assert delta > 0
    shown = apply_set(conn, [line("xp_rate_set", {"event": "habit_completion", "xp": 15})])
    assert shown == [
        f"From {TOMORROW}: habit completion 5 → 15 XP. Applies to every Habit (3 now), not one. "
        f"Last 30 days at the new rate: {delta:+d} XP."
    ]


def test_the_applied_row_is_tomorrow_and_the_hypothetical_never_leaks(conn, habits):
    before = conn.execute("SELECT COUNT(*) FROM xp_rate").fetchone()[0]
    second = hypothetical_delta(conn, 20)
    shown = apply_set(conn, [
        line("xp_rate_set", {"event": "habit_completion", "xp": 15}),
        line("xp_rate_set", {"event": "habit_completion", "xp": 20}),
    ])
    assert shown[1].startswith(f"From {TOMORROW}: habit completion 15 → 20 XP.")
    assert shown[1].endswith(f"Last 30 days at the new rate: {second:+d} XP.")
    added = conn.execute(
        "SELECT xp, effective_from FROM xp_rate ORDER BY id LIMIT -1 OFFSET ?", (before,)
    ).fetchall()
    assert [tuple(row) for row in added] == [(15, TOMORROW.isoformat()), (20, TOMORROW.isoformat())]


def test_xp_rate_takes_only_an_xp_event(conn):
    assert "field 'event'" in refusal(conn, [line("xp_rate_set", {"event": "gym_visit", "xp": 15})])


@pytest.mark.parametrize(("xp", "message"), [(5, "changes nothing"), (-1, "negative")])
def test_xp_rate_that_changes_nothing_or_goes_negative_is_refused(conn, xp, message):
    assert message in refusal(conn, [line("xp_rate_set", {"event": "habit_completion", "xp": xp})])


def test_context_lists_the_xp_rates_in_force(conn):
    set_xp_rate(conn, XpEvent.GOAL_ACHIEVED, 150, TOMORROW)
    rates = agent_context(conn, TODAY)["xp_rates"]
    assert rates == [
        {"event": "habit_completion", "xp": 5}, {"event": "allowance_period_met", "xp": 5},
        {"event": "goal_achieved", "xp": 100}, {"event": "task_completed", "xp": 5},
    ]
