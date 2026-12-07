"""Ticket 171: history lines (Corrections and Backfills) apply through the
existing writers, only on the user's own words, only for days already
closed, and show what they move in closed periods."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowances import AllowancePeriod, Direction, bound_versions_for, create_allowance
from core.change_sets.approve import Applied, Refused, approve_change_set
from core.change_sets.lines import HISTORY_KINDS
from core.change_sets.store import (
    ChangeSetRefused, ProposedLine, get_change_set, propose_change_set,
)
from core.coaching_note import store_coaching_note
from core.entries import create_entry
from core.goal_readings import add_reading
from core.goals import GoalKind, MeasureKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit, schedule_versions_for
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 12, 6)
PERSONAL = 5
FITNESS = 1
EVERY_DAY = list(range(7))


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def _apply_one(conn: sqlite3.Connection, kind: str, payload: dict) -> str:
    set_id = propose_change_set(
        conn, "one line", [ProposedLine(kind, payload, "you said: I did go that day", "chat")], TODAY
    )
    shown = get_change_set(conn, set_id).lines[0].shown_impact
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied((1,))
    return shown


def _refusal(conn: sqlite3.Connection, kind: str, payload: dict, source: str = "chat", **kw) -> str:
    with pytest.raises(ChangeSetRefused) as refused:
        propose_change_set(conn, "one line", [ProposedLine(kind, payload, "a reason", source, **kw)], TODAY)
    assert conn.execute("SELECT COUNT(*) FROM change_set").fetchone()[0] == 0
    return refused.value.message


@pytest.fixture
def habit(conn: sqlite3.Connection) -> int:
    """Every day from Nov 1: an 11-day run, a gap, then Nov 27–30 and Dec 2–5
    either side of a missed Dec 1."""
    habit_id = create_habit(conn, PERSONAL, "Stretch", ScheduleKind.WEEKDAY_SET, date(2026, 11, 1),
                            weekdays=EVERY_DAY)
    done = _days(date(2026, 11, 1), date(2026, 11, 11)) + _days(date(2026, 11, 27), date(2026, 11, 30))
    for day in done + _days(date(2026, 12, 2), date(2026, 12, 5)):
        log_completion(conn, habit_id, day, day, source=Source.BOT)
    return habit_id


def _calories(conn: sqlite3.Connection, bound: int = 2400) -> int:
    return create_allowance(conn, FITNESS, "Calories", Direction.CAP, AllowancePeriod.DAY,
                            Unit.CALORIES, bound, date(2026, 11, 1))


def _completed(conn: sqlite3.Connection, habit_id: int, day: date) -> bool:
    return conn.execute(
        "SELECT COUNT(*) FROM habit_completion WHERE habit_id = ? AND completed_on = ? AND voided_at IS NULL",
        (habit_id, day.isoformat()),
    ).fetchone()[0] == 1


def test_history_kinds_are_the_seven():
    assert {kind.value for kind in HISTORY_KINDS} == {
        "habit_backfill", "habit_void", "entry_backfill", "entry_void", "reading_backfill",
        "habit_correct", "allowance_correct",
    }


# --- each kind dry-runs, shows its impact, and lands through its writer ---


def test_habit_backfill(conn, habit):
    shown = _apply_one(conn, "habit_backfill", {"habit_id": habit, "completed_on": "2026-12-01"})
    assert shown == "Tue 2026-12-01 marked done: streak 4 → 9, Best 11 unchanged."
    assert _completed(conn, habit, date(2026, 12, 1))


def test_habit_void(conn, habit):
    shown = _apply_one(conn, "habit_void", {"habit_id": habit, "completed_on": "2026-11-11"})
    assert shown == "Wed 2026-11-11 no longer done: streak 4 → 4, Best 11 → 10."
    assert not _completed(conn, habit, date(2026, 11, 11))


def test_entry_backfill(conn):
    calories = _calories(conn)
    create_entry(conn, 2000, Unit.CALORIES, date(2026, 12, 1), [calories], date(2026, 12, 1), source=Source.BOT)
    shown = _apply_one(conn, "entry_backfill", {
        "allowance_ids": [calories], "amount": 450, "unit": "CALORIES", "occurred_on": "2026-12-01",
    })
    assert shown == '+450 CALORIES on 2026-12-01 against "Calories": that day goes met → breached.'
    rows = conn.execute("SELECT amount, source FROM entry WHERE voided_at IS NULL ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [(2000, "bot"), (450, "bot")]


def test_entry_void(conn):
    calories = _calories(conn)
    entry_id = create_entry(conn, 2600, Unit.CALORIES, date(2026, 12, 1), [calories], date(2026, 12, 1),
                            source=Source.BOT)
    shown = _apply_one(conn, "entry_void", {"entry_id": entry_id})
    assert shown == '−2600 CALORIES on 2026-12-01 against "Calories": that day goes breached → met.'
    assert conn.execute("SELECT voided_at FROM entry WHERE id = ?", (entry_id,)).fetchone()[0] is not None


def test_entry_void_names_every_entry_of_its_log(conn):
    calories = _calories(conn)
    protein = create_allowance(conn, FITNESS, "Protein", Direction.FLOOR, AllowancePeriod.DAY,
                               Unit.GRAMS, 100, date(2026, 11, 1))
    day = date(2026, 12, 1)
    first = create_entry(conn, 2600, Unit.CALORIES, day, [calories], day, source=Source.BOT, log_group="meal")
    create_entry(conn, 120, Unit.GRAMS, day, [protein], day, source=Source.BOT, log_group="meal")
    shown = _apply_one(conn, "entry_void", {"entry_id": first})
    assert shown == ('−2600 CALORIES on 2026-12-01 against "Calories": that day goes breached → met.\n'
                     f'−{Unit.GRAMS.format(120)} GRAMS on 2026-12-01 against "Protein": that day goes met → missed.')
    assert conn.execute("SELECT COUNT(*) FROM entry WHERE voided_at IS NULL").fetchone()[0] == 0


def test_reading_backfill(conn):
    goal_id = create_goal(conn, FITNESS, "Weight", GoalKind.OPEN_ENDED, unit=Unit.POUNDS,
                          measure_kind=MeasureKind.LEVEL, start_value=1900, target_value=1800)
    conn.execute("UPDATE goal SET created_at = '2026-11-01T17:00:00.000Z' WHERE id = ?", (goal_id,))
    conn.commit()
    add_reading(conn, goal_id, 1830, date(2026, 11, 17), date(2026, 11, 17), source=Source.BOT)
    shown = _apply_one(conn, "reading_backfill", {"goal_id": goal_id, "amount": 1824, "occurred_on": "2026-11-25"})
    assert shown == "Reading 182.4 on 2026-11-25: current 183.0 → 182.4."
    assert conn.execute("SELECT COUNT(*) FROM goal_reading WHERE goal_id = ?", (goal_id,)).fetchone()[0] == 2


def test_allowance_correct_counts_the_closed_periods_that_change(conn):
    calories = _calories(conn)
    for day in (date(2026, 11, 10), date(2026, 11, 20), date(2026, 11, 25)):
        create_entry(conn, 2300, Unit.CALORIES, day, [calories], day, source=Source.BOT)
    version_id = bound_versions_for(conn, calories)[0]["id"]
    shown = _apply_one(conn, "allowance_correct", {"allowance_id": calories, "version_id": version_id, "amount": 2100})
    assert shown == ("Corrects the bound from 2026-11-01 as never true: 2400 → 2100; "
                     "3 closed periods change outcome; Best 35 → 10.")
    assert bound_versions_for(conn, calories)[0]["amount"] == 2100


def test_habit_correct_counts_days_no_longer_due(conn, habit):
    version_id = schedule_versions_for(conn, habit)[0]["id"]
    shown = _apply_one(conn, "habit_correct", {
        "habit_id": habit, "version_id": version_id, "weekdays": [0, 1, 2, 3, 4],
    })
    assert shown == ("Corrects the schedule from 2026-11-01 as never true: Mon Tue Wed Thu Fri Sat Sun → "
                     "Mon Tue Wed Thu Fri; 10 closed periods change outcome; Best 11 → 8.")
    assert schedule_versions_for(conn, habit)[0]["weekdays"] == "0,1,2,3,4"


# --- the coaching clause names a month only when a note exists for it ---


def test_the_coaching_clause_appears_only_when_that_month_has_a_note(conn, habit):
    without = propose_change_set(conn, "x", [ProposedLine(
        "habit_backfill", {"habit_id": habit, "completed_on": "2026-11-20"}, "you said", "chat")], TODAY)
    assert "coaching" not in get_change_set(conn, without).lines[0].shown_impact
    store_coaching_note(conn, "2026-11", "November went well.")
    shown = _apply_one(conn, "habit_backfill", {"habit_id": habit, "completed_on": "2026-11-20"})
    assert shown == ("Fri 2026-11-20 marked done: streak 4 → 4, Best 11 unchanged; "
                     "re-folds November's coaching note.")
    assert conn.execute("SELECT period_key FROM coaching_note_regen_queue").fetchall()[0][0] == "2026-11"


# --- history lines need the user's own words ---


@pytest.mark.parametrize("kind", sorted(HISTORY_KINDS))
@pytest.mark.parametrize("source", ["log", "standing_fact"])
def test_a_history_line_not_from_chat_is_refused(conn, kind, source):
    fact = None
    if source == "standing_fact":
        fact = conn.execute(
            "INSERT INTO standing_fact (statement, quote, said_on) VALUES ('s', 'q', '2026-12-01')"
        ).lastrowid
        conn.commit()
    payloads = {
        "habit_backfill": {"habit_id": 1, "completed_on": "2026-12-01"},
        "habit_void": {"habit_id": 1, "completed_on": "2026-12-01"},
        "entry_backfill": {"allowance_ids": [1], "amount": 1, "unit": "CALORIES", "occurred_on": "2026-12-01"},
        "entry_void": {"entry_id": 1},
        "reading_backfill": {"goal_id": 1, "amount": 1, "occurred_on": "2026-12-01"},
        "habit_correct": {"habit_id": 1, "version_id": 1, "n_per_week": 2},
        "allowance_correct": {"allowance_id": 1, "version_id": 1, "amount": 1},
    }
    message = _refusal(conn, kind, payloads[kind], source, reason_fact_id=fact)
    assert message == "a history line needs your own words: reason_source must be 'chat'"


def test_approval_rechecks_a_history_lines_source(conn, habit):
    set_id = propose_change_set(conn, "x", [ProposedLine(
        "habit_backfill", {"habit_id": habit, "completed_on": "2026-12-01"}, "you said", "chat")], TODAY)
    conn.execute("UPDATE change_set_line SET reason_source = 'log' WHERE change_set_id = ?", (set_id,))
    conn.commit()
    result = approve_change_set(conn, set_id, TODAY, Source.BOT)
    assert result == Refused(1, "a history line needs your own words: reason_source must be 'chat'")
    assert not _completed(conn, habit, date(2026, 12, 1))


# --- a backfill is for a closed day, not today's capture and not before the start ---


@pytest.mark.parametrize("day", [TODAY, TODAY + timedelta(days=1)])
def test_a_backfill_dated_today_or_later_is_refused(conn, habit, day):
    calories = _calories(conn)
    goal_id = create_goal(conn, FITNESS, "Weight", GoalKind.OPEN_ENDED, unit=Unit.POUNDS,
                          measure_kind=MeasureKind.LEVEL, start_value=1900, target_value=1800)
    conn.execute("UPDATE goal SET created_at = '2026-11-01T17:00:00.000Z'")
    conn.commit()
    expected = f"a backfill is for a day before today ({TODAY}), not {day}"
    assert _refusal(conn, "habit_backfill", {"habit_id": habit, "completed_on": str(day)}) == expected
    assert _refusal(conn, "entry_backfill", {
        "allowance_ids": [calories], "amount": 450, "unit": "CALORIES", "occurred_on": str(day),
    }) == expected
    assert _refusal(conn, "reading_backfill", {"goal_id": goal_id, "amount": 1824, "occurred_on": str(day)}) == expected


def test_a_backfill_before_the_entity_started_is_refused(conn, habit):
    calories = _calories(conn)
    goal_id = create_goal(conn, FITNESS, "Weight", GoalKind.OPEN_ENDED, unit=Unit.POUNDS,
                          measure_kind=MeasureKind.LEVEL, start_value=1900, target_value=1800)
    conn.execute("UPDATE goal SET created_at = '2026-11-02T07:30:00.000Z'")  # Nov 1, Pacific
    conn.commit()
    assert _refusal(conn, "habit_backfill", {"habit_id": habit, "completed_on": "2026-10-31"}) == (
        f"habit {habit} starts 2026-11-01; 2026-10-31 is before it")
    assert _refusal(conn, "entry_backfill", {
        "allowance_ids": [calories], "amount": 450, "unit": "CALORIES", "occurred_on": "2026-10-31",
    }) == f"allowance {calories} starts 2026-11-01; 2026-10-31 is before it"
    assert _refusal(conn, "reading_backfill", {"goal_id": goal_id, "amount": 1824, "occurred_on": "2026-10-31"}) == (
        f"goal {goal_id} starts 2026-11-01; 2026-10-31 is before it")
