"""Ticket 166: every slice-1 Change set line kind dry-runs, shows its impact
in the spec's D5 wording, and lands on the live database only at approval."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowances import AllowancePeriod, Direction, create_allowance
from core.change_sets.approve import Applied, approve_change_set
from core.change_sets.store import ProposedLine, get_change_set, propose_change_set
from core.goal_progress import LinkedKind, link_to_goal
from core.goals import GoalKind, create_goal
from core.habit_log import log_completion
from core.habits import ScheduleKind, create_habit
from core.sources import Source
from core.units import Unit

TODAY = date(2026, 12, 6)
PERSONAL = 5
FITNESS = 1


def _apply_one(conn: sqlite3.Connection, kind: str, payload: dict) -> str:
    """Propose a one-line set, approve it, and return the impact it showed."""
    set_id = propose_change_set(
        conn, "one line", [ProposedLine(kind, payload, "you said so", "chat")], TODAY
    )
    shown = get_change_set(conn, set_id).lines[0].shown_impact
    assert approve_change_set(conn, set_id, TODAY, Source.BOT) == Applied((1,))
    return shown


def _habit(conn: sqlite3.Connection, **kw) -> int:
    kw.setdefault("weekdays", [0, 2, 4])
    return create_habit(conn, PERSONAL, "Driving practice", ScheduleKind.WEEKDAY_SET,
                        date(2026, 11, 1), **kw)


def _goal(conn: sqlite3.Connection) -> int:
    return create_goal(conn, PERSONAL, "Driver's licence", GoalKind.DATED,
                       target_date=date(2027, 6, 1))


def _allowance(conn: sqlite3.Connection) -> int:
    return create_allowance(conn, FITNESS, "Calories", Direction.CAP, AllowancePeriod.DAY,
                            Unit.CALORIES, 2400, date(2026, 12, 1))


def test_goal_create(conn):
    shown = _apply_one(conn, "goal_create", {
        "area_id": PERSONAL, "name": "Driver's licence", "kind": "dated",
        "target_date": "2027-06-01",
    })
    assert shown == 'New Goal "Driver\'s licence" in Personal.\nPermanent: Dated, target 2027-06-01.'
    row = conn.execute("SELECT * FROM goal WHERE name = ?", ("Driver's licence",)).fetchone()
    assert (row["kind"], row["target_date"]) == ("dated", "2027-06-01")


def test_goal_create_open_ended_measured(conn):
    shown = _apply_one(conn, "goal_create", {
        "area_id": FITNESS, "name": "Lose weight", "kind": "open_ended",
        "unit": "POUNDS", "measure_kind": "level", "start_value": 1900, "target_value": 1800,
    })
    assert shown == 'New Goal "Lose weight" in Fitness.\nPermanent: Open-ended; measure level in POUNDS.'


def test_goal_edit(conn):
    goal_id = create_goal(conn, PERSONAL, "Licence", GoalKind.OPEN_ENDED)
    shown = _apply_one(conn, "goal_edit", {
        "goal_id": goal_id, "name": "Driver's licence", "review_cadence_days": 14,
    })
    assert shown == "name: Licence → Driver's licence\nreview_cadence_days: 30 → 14"
    row = conn.execute("SELECT * FROM goal WHERE id = ?", (goal_id,)).fetchone()
    assert (row["name"], row["review_cadence_days"]) == ("Driver's licence", 14)


def test_goal_link(conn):
    goal_id, habit_id = _goal(conn), _habit(conn)
    shown = _apply_one(conn, "goal_link", {
        "goal_id": goal_id, "entity_kind": "habit", "entity_id": habit_id,
    })
    assert shown == '"Driving practice" now serves "Driver\'s licence".'
    assert conn.execute(
        "SELECT COUNT(*) FROM goal_link_live WHERE goal_id = ? AND entity_id = ?",
        (goal_id, habit_id),
    ).fetchone()[0] == 1


def test_goal_unlink(conn):
    goal_id, habit_id = _goal(conn), _habit(conn)
    link_to_goal(conn, goal_id, LinkedKind.HABIT, habit_id)
    shown = _apply_one(conn, "goal_unlink", {
        "goal_id": goal_id, "entity_kind": "habit", "entity_id": habit_id,
    })
    assert shown == '"Driving practice" no longer serves "Driver\'s licence".'
    assert conn.execute("SELECT COUNT(*) FROM goal_link_live").fetchone()[0] == 0


def test_habit_create_weekdays(conn):
    shown = _apply_one(conn, "habit_create", {
        "area_id": PERSONAL, "name": "Driving practice", "schedule_kind": "weekday_set",
        "weekdays": [0, 2, 4],
    })
    assert shown == ('New Habit "Driving practice" in Personal, from 2026-12-06.\n'
                     "Permanent: schedule Mon Wed Fri.")
    version = conn.execute(
        "SELECT v.* FROM habit_schedule_version v JOIN habit h ON h.id = v.habit_id "
        "WHERE h.name = 'Driving practice'"
    ).fetchone()
    assert (version["weekdays"], version["effective_from"]) == ("0,2,4", "2026-12-06")


def test_habit_create_n_per_week(conn):
    shown = _apply_one(conn, "habit_create", {
        "area_id": PERSONAL, "name": "Driving practice", "schedule_kind": "n_per_week",
        "n_per_week": 3,
    })
    assert shown == ('New Habit "Driving practice" in Personal, from 2026-12-06.\n'
                     "Permanent: schedule 3× per week, week resets Sundays.")


def test_habit_supersede_weekdays(conn):
    habit_id = _habit(conn)
    shown = _apply_one(conn, "habit_supersede", {"habit_id": habit_id, "weekdays": [0, 2]})
    assert shown == "From 2026-12-07: Mon Wed Fri → Mon Wed"
    latest = conn.execute(
        "SELECT * FROM habit_schedule_version WHERE habit_id = ? ORDER BY id DESC", (habit_id,)
    ).fetchone()
    assert (latest["weekdays"], latest["effective_from"]) == ("0,2", "2026-12-07")


def test_habit_supersede_count(conn):
    habit_id = create_habit(conn, PERSONAL, "Driving practice", ScheduleKind.N_PER_WEEK,
                            date(2026, 11, 30), n_per_week=3)
    shown = _apply_one(conn, "habit_supersede", {"habit_id": habit_id, "n_per_week": 4})
    assert shown == "From 2026-12-07: 3×/week → 4×/week"


def test_habit_archive(conn):
    habit_id = _habit(conn, weekdays=range(7))
    for day in [date(2026, 11, 1) + timedelta(i) for i in range(10)] + [
        date(2026, 12, 3), date(2026, 12, 4), date(2026, 12, 5)
    ]:
        log_completion(conn, habit_id, day, TODAY, source=Source.WEB)
    shown = _apply_one(conn, "habit_archive", {"habit_id": habit_id})
    assert shown == "Ends a 3-day streak; Best 10 unchanged."
    assert conn.execute("SELECT deleted_at FROM habit WHERE id = ?", (habit_id,)).fetchone()[0]


def test_habit_archive_without_a_streak(conn):
    habit_id = _habit(conn)
    assert _apply_one(conn, "habit_archive", {"habit_id": habit_id}) == (
        "No running streak; Best 0 unchanged."
    )


def test_allowance_create(conn):
    shown = _apply_one(conn, "allowance_create", {
        "area_id": FITNESS, "name": "Calories", "direction": "cap", "period": "day",
        "unit": "CALORIES", "bound_amount": 2400,
    })
    assert shown == ('New Allowance "Calories" in Fitness, from 2026-12-06, bound 2400 CALORIES.\n'
                     "Permanent: Cap (spend down to), per day, CALORIES.")
    version = conn.execute("SELECT * FROM allowance_bound_version").fetchone()
    assert (version["amount"], version["effective_from"]) == (2400, "2026-12-06")


def test_allowance_supersede(conn):
    allowance_id = _allowance(conn)
    shown = _apply_one(conn, "allowance_supersede", {"allowance_id": allowance_id, "new_amount": 2100})
    assert shown == "From 2026-12-07: 2400 → 2100 CALORIES"
    latest = conn.execute(
        "SELECT * FROM allowance_bound_version WHERE allowance_id = ? ORDER BY id DESC",
        (allowance_id,),
    ).fetchone()
    assert (latest["amount"], latest["effective_from"]) == (2100, "2026-12-07")


def test_allowance_archive(conn):
    allowance_id = _allowance(conn)
    shown = _apply_one(conn, "allowance_archive", {"allowance_id": allowance_id})
    assert shown == "Stops being due from 2026-12-07; ends a 5-day streak."
    assert conn.execute(
        "SELECT archived_from FROM allowance WHERE id = ?", (allowance_id,)
    ).fetchone()[0] == "2026-12-07"


def test_task_create(conn):
    shown = _apply_one(conn, "task_create", {
        "area_id": PERSONAL, "body": "Book driving test", "due_date": "2026-12-20",
    })
    assert shown == 'New Task "Book driving test" in Personal, due 2026-12-20.'
    row = conn.execute("SELECT * FROM item WHERE body = 'Book driving test'").fetchone()
    assert (row["kind"], row["due_date"], row["source"]) == ("Task", "2026-12-20", "bot")


def test_weight_set(conn):
    habit_id = _habit(conn)
    shown = _apply_one(conn, "weight_set", {
        "entity_kind": "habit", "entity_id": habit_id, "weight": "heavy",
    })
    assert shown == "From 2026-12-07: weight standard → heavy."
    row = conn.execute("SELECT * FROM entity_weight WHERE entity_id = ?", (habit_id,)).fetchone()
    assert (row["entity_kind"], row["weight"], row["effective_from"]) == ("habit", 3, "2026-12-07")
