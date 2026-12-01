"""Ticket 147b D2/D3/D4/D6 -- the `goal_checkpoint` table, the plan act, the
weight verdicts and editing a target (CONTEXT.md "Checkpoint"; LVTM-0038 as
amended). Amounts are scaled ints (LVTM-0007): 215.0 lb is 2150.

The plan below is the user's: on Dec 1 a 215.0 lb weigh-in, 185.0 lb by
2027-04-30, an even split of 6.0 lb a month.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from bot_ops.classifier_prompt import load_context
from core.goal_checkpoint_folds import checkpoint_folds
from core.goal_checkpoints import edit_checkpoint_target, insert_checkpoint_without_commit, month_ends
from core.goal_overdue import list_overdue_goals
from core.goal_plan import plan_goal
from core.goal_readings import add_reading, list_live_readings, void_reading
from core.goals import GoalKind, create_goal, get_goal
from core.sources import Source

DEC1 = date(2026, 12, 1)
END = date(2027, 4, 30)
DUES = ["2026-12-31", "2027-01-31", "2027-02-28", "2027-03-31", "2027-04-30"]
TARGETS = [2090, 2030, 1970, 1910, 1850]


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _open_ended(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area(conn), "Outcome goal", GoalKind.OPEN_ENDED)


def _planned(conn: sqlite3.Connection, targets: list[int] = TARGETS, start: int = 2150, end: int = 1850) -> int:
    goal_id = _open_ended(conn)
    plan_goal(conn, goal_id, today=DEC1, target_date=END, start_value=start, target_value=end, weight_targets=targets)
    return goal_id


def _weights(conn: sqlite3.Connection, goal_id: int, today: date) -> list[dict]:
    return [c for c in checkpoint_folds(conn, goal_id, today)["checkpoints"] if c["kind"] == "weight"]


def _reading(conn: sqlite3.Connection, goal_id: int, amount: int, on: date) -> int:
    return add_reading(conn, goal_id, amount, on, on, source=Source.WEB)


# ---------------------------------------------------------------------------
# Month ends
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("today", "target", "expected"),
    [
        (DEC1, END, DUES),
        (date(2026, 12, 10), date(2027, 2, 14), ["2026-12-31", "2027-01-31", "2027-02-14"]),
        (date(2026, 12, 10), date(2026, 12, 20), ["2026-12-20"]),
        (date(2027, 1, 31), date(2027, 2, 28), ["2027-01-31", "2027-02-28"]),
        (date(2027, 2, 1), date(2028, 2, 29), None),
    ],
    ids=["the-plan", "mid-month-end", "same-month", "today-is-a-month-end", "leap-year"],
)
def test_month_ends(today: date, target: date, expected: list[str] | None) -> None:
    ends = [d.isoformat() for d in month_ends(today, target)]
    if expected is None:
        assert len(ends) == 13 and ends[0] == "2027-02-28" and ends[-1] == "2028-02-29"
    else:
        assert ends == expected


# ---------------------------------------------------------------------------
# The table (D2)
# ---------------------------------------------------------------------------


def _raw_insert(conn: sqlite3.Connection, goal_id: int, kind: str, due_on: str, target: int | None) -> None:
    conn.execute(
        "INSERT INTO goal_checkpoint (goal_id, kind, due_on, target_value) VALUES (?, ?, ?, ?)",
        (goal_id, kind, due_on, target),
    )


@pytest.mark.parametrize(
    ("kind", "due_on", "target"),
    [
        ("weight", "2027-05-31", None),
        ("strength", "2027-05-31", 1800),
        ("cardio", "2027-05-31", None),
        ("weight", "May 31", 1800),
    ],
    ids=["weight-without-target", "strength-with-target", "unknown-kind", "not-a-date"],
)
def test_the_table_refuses_a_malformed_row(conn: sqlite3.Connection, kind: str, due_on: str, target: int | None) -> None:
    goal_id = _planned(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _raw_insert(conn, goal_id, kind, due_on, target)


def test_at_most_one_live_checkpoint_per_goal_kind_and_day(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _raw_insert(conn, goal_id, "weight", "2026-12-31", 2000)
    conn.rollback()
    conn.execute("UPDATE goal_checkpoint SET deleted_at = 'x' WHERE kind = 'weight' AND due_on = '2026-12-31'")
    _raw_insert(conn, goal_id, "weight", "2026-12-31", 2000)


def test_ids_are_autoincrement(conn: sqlite3.Connection) -> None:
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'goal_checkpoint'").fetchone()[0]
    assert "AUTOINCREMENT" in sql


def test_a_checkpoint_needs_a_live_dated_goal_and_a_due_on_by_its_date(conn: sqlite3.Connection) -> None:
    open_ended = _open_ended(conn)
    with pytest.raises(ValueError, match="not Dated"):
        insert_checkpoint_without_commit(conn, open_ended, "strength", DEC1, None)
    dated = create_goal(conn, _area(conn), "Dated", GoalKind.DATED, target_date=END)
    with pytest.raises(ValueError, match="after its Goal's target_date"):
        insert_checkpoint_without_commit(conn, dated, "strength", date(2027, 5, 1), None)
    with pytest.raises(ValueError, match="no measure"):
        insert_checkpoint_without_commit(conn, dated, "weight", END, 1850)
    insert_checkpoint_without_commit(conn, dated, "strength", END, None)


# ---------------------------------------------------------------------------
# The plan act (D3)
# ---------------------------------------------------------------------------


def test_plan_converts_writes_the_first_reading_and_two_checkpoints_a_month(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    goal = get_goal(conn, goal_id)
    assert (goal["kind"], goal["target_date"], goal["unit"], goal["measure_kind"]) == (
        "dated", "2027-04-30", "POUNDS", "level",
    )
    assert (goal["start_value"], goal["target_value"]) == (2150, 1850)
    assert [(r["amount"], r["occurred_on"], r["source"]) for r in list_live_readings(conn, goal_id)] == [
        (2150, "2026-12-01", "web"),
    ]
    rows = conn.execute(
        "SELECT kind, due_on, target_value FROM goal_checkpoint_live WHERE goal_id = ? ORDER BY due_on, kind",
        (goal_id,),
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        row for due, t in zip(DUES, TARGETS, strict=True) for row in (("strength", due, None), ("weight", due, t))
    ]


def _assert_untouched(conn: sqlite3.Connection, goal_id: int) -> None:
    goal = get_goal(conn, goal_id)
    assert (goal["kind"], goal["target_date"], goal["measure_kind"], goal["review_cadence_days"]) == (
        "open_ended", None, None, 30,
    )
    assert list_live_readings(conn, goal_id) == []
    assert conn.execute("SELECT COUNT(*) FROM goal_checkpoint").fetchone()[0] == 0


@pytest.mark.parametrize(
    "targets",
    [
        TARGETS[:-1],
        [*TARGETS, 1850],
        [2090, 2030, 1970, 1910, 1860],
        [2090, 2100, 1970, 1910, 1850],
        [2200, 2030, 1970, 1910, 1850],
        [2090, 2030, 1970.5, 1910, 1850],
    ],
    ids=["one-month-short", "one-month-over", "last-is-not-the-target", "moves-backwards", "past-the-start", "a-float"],
)
def test_a_refused_plan_leaves_the_goal_open_ended_with_no_reading(conn: sqlite3.Connection, targets: list) -> None:
    goal_id = _open_ended(conn)
    with pytest.raises(ValueError):
        plan_goal(conn, goal_id, today=DEC1, target_date=END, start_value=2150, target_value=1850, weight_targets=targets)
    _assert_untouched(conn, goal_id)


def test_a_flat_month_is_allowed(conn: sqlite3.Connection) -> None:
    _planned(conn, [2090, 2090, 1970, 1910, 1850])


def test_an_ascending_plan(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn, [1880, 1910, 1940, 1970, 2000], start=1850, end=2000)
    assert [c["target_value"] for c in _weights(conn, goal_id, DEC1)] == [1880, 1910, 1940, 1970, 2000]


# ---------------------------------------------------------------------------
# Weight verdicts (D4)
# ---------------------------------------------------------------------------


def test_in_progress_until_the_due_date_has_passed(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    _reading(conn, goal_id, 2080, date(2026, 12, 20))
    dec = _weights(conn, goal_id, date(2026, 12, 31))[0]
    assert (dec["verdict"], dec["current"], dec["editable"]) == ("in_progress", True, True)


def test_met_when_the_last_completed_weeks_mean_by_the_date_is_at_or_under_the_target(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    # Dec 31 is a Thursday: the week Dec 21-27 judges it (mean 2090). The
    # Dec 31 weigh-in is in a week that had not completed by the due date.
    _reading(conn, goal_id, 2095, date(2026, 12, 22))
    _reading(conn, goal_id, 2085, date(2026, 12, 24))
    _reading(conn, goal_id, 2200, date(2026, 12, 31))
    dec = _weights(conn, goal_id, date(2027, 1, 1))[0]
    assert (dec["verdict"], dec["closing_value"], dec["current"], dec["editable"]) == ("met", 2090, False, False)


def test_missed_when_the_last_completed_weeks_mean_is_over_the_target(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    _reading(conn, goal_id, 2080, date(2026, 12, 22))
    _reading(conn, goal_id, 2102, date(2026, 12, 24))
    _reading(conn, goal_id, 2000, date(2026, 12, 30))
    assert _weights(conn, goal_id, date(2027, 1, 1))[0]["verdict"] == "missed"


def test_a_reading_after_the_date_does_not_count(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    _reading(conn, goal_id, 2100, date(2026, 12, 22))
    _reading(conn, goal_id, 2050, date(2027, 1, 1))
    dec = _weights(conn, goal_id, date(2027, 1, 2))[0]
    assert (dec["verdict"], dec["closing_value"], dec["current_value"]) == ("missed", 2100, 2100)


def test_a_voided_reading_does_not_count(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    _reading(conn, goal_id, 2100, date(2026, 12, 22))
    void_reading(conn, _reading(conn, goal_id, 2080, date(2026, 12, 23)))
    assert _weights(conn, goal_id, date(2027, 1, 1))[0]["verdict"] == "missed"


def test_ascending_direction(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn, [1880, 1910, 1940, 1970, 2000], start=1850, end=2000)
    _reading(conn, goal_id, 1880, date(2026, 12, 22))
    _reading(conn, goal_id, 1905, date(2027, 1, 26))
    jan1, feb1 = date(2027, 1, 1), date(2027, 2, 1)
    assert _weights(conn, goal_id, jan1)[0]["verdict"] == "met"
    assert [c["verdict"] for c in _weights(conn, goal_id, feb1)[:2]] == ["met", "missed"]


def test_expected_today_is_the_line_at_the_sunday_of_the_weeks_mean(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    # Dec 1 -> Dec 31 is 30 days from 215.0 to 209.0: 0.2 lb a day. The week
    # Dec 7-13 averages 214.5; its line is read at Sunday Dec 13, 12 days in.
    _reading(conn, goal_id, 2140, date(2026, 12, 9))
    _reading(conn, goal_id, 2150, date(2026, 12, 11))
    today = date(2026, 12, 16)
    dec = _weights(conn, goal_id, today)[0]
    assert (dec["window_start"], dec["start_target"], dec["expected_today"], dec["behind_by"]) == (
        "2026-12-01", 2150, 2126, 19,
    )
    _reading(conn, goal_id, 2000, date(2026, 12, 12))
    assert _weights(conn, goal_id, today)[0]["behind_by"] == 2097 - 2126


def test_a_later_month_starts_its_line_at_the_previous_target(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    # Dec 31 -> Jan 31 is 31 days from 209.0 to 203.0; the week Jan 4-10
    # averages 209.0 and its line is read at Sunday Jan 10, 10 days in.
    _reading(conn, goal_id, 2080, date(2027, 1, 6))
    _reading(conn, goal_id, 2100, date(2027, 1, 8))
    jan = _weights(conn, goal_id, date(2027, 1, 16))[1]
    assert (jan["window_start"], jan["start_target"], jan["expected_today"], jan["behind_by"], jan["current"]) == (
        "2026-12-31", 2090, 2071, 19, True,
    )


def test_behind_by_on_an_ascending_goal(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn, [1880, 1910, 1940, 1970, 2000], start=1850, end=2000)
    _reading(conn, goal_id, 1850, date(2026, 12, 8))
    _reading(conn, goal_id, 1860, date(2026, 12, 10))
    dec = _weights(conn, goal_id, date(2026, 12, 16))[0]
    assert (dec["expected_today"], dec["behind_by"]) == (1862, 7)


def test_current_is_the_first_month_not_yet_past(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    folds = checkpoint_folds(conn, goal_id, date(2027, 2, 1))
    assert folds["current_due_on"] == "2027-02-28"
    assert [(c["kind"], c["due_on"]) for c in folds["checkpoints"] if c["current"]] == [
        ("weight", "2027-02-28"), ("strength", "2027-02-28"),
    ]
    assert checkpoint_folds(conn, goal_id, date(2027, 5, 1))["current_due_on"] is None


# ---------------------------------------------------------------------------
# Invisible to the Goal machinery (D2)
# ---------------------------------------------------------------------------


def test_checkpoints_are_invisible_to_the_overdue_scan_and_the_classifier(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    # Every Checkpoint is past and the weight ones are missed; the Goal is not yet due.
    after_the_last_but_one = date(2027, 4, 1)
    assert list_overdue_goals(conn, after_the_last_but_one) == []
    assert [g["id"] for g in load_context(conn).measured_goals] == [goal_id]
    assert [g.goal_id for g in list_overdue_goals(conn, date(2027, 5, 1))] == [goal_id]


# ---------------------------------------------------------------------------
# Editing a target (D6)
# ---------------------------------------------------------------------------


def _checkpoint_id(conn: sqlite3.Connection, goal_id: int, kind: str, due_on: str) -> int:
    return conn.execute(
        "SELECT id FROM goal_checkpoint_live WHERE goal_id = ? AND kind = ? AND due_on = ?",
        (goal_id, kind, due_on),
    ).fetchone()[0]


def test_an_open_weight_target_may_be_edited(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    jan = _checkpoint_id(conn, goal_id, "weight", "2027-01-31")
    edit_checkpoint_target(conn, goal_id, jan, 2040, date(2027, 1, 31))
    assert [c["target_value"] for c in _weights(conn, goal_id, DEC1)] == [2090, 2040, 1970, 1910, 1850]


@pytest.mark.parametrize(
    ("kind", "due_on", "value", "today", "error"),
    [
        ("weight", "2026-12-31", 2080, date(2027, 1, 1), "passed"),
        ("strength", "2027-01-31", 2040, DEC1, "only a weight"),
        ("weight", "2027-01-31", 2100, DEC1, "move from start_value"),
        ("weight", "2027-04-30", 1860, DEC1, "last weight target"),
        ("weight", "2027-01-31", 2040.0, DEC1, "integer"),
        ("weight", "2027-01-31", True, DEC1, "integer"),
        ("weight", "2027-01-31", 2030, DEC1, "unchanged"),
    ],
    ids=["closed", "strength", "out-of-order", "the-last", "float", "bool", "no-op"],
)
def test_an_edit_is_refused(
    conn: sqlite3.Connection, kind: str, due_on: str, value: object, today: date, error: str,
) -> None:
    goal_id = _planned(conn)
    checkpoint_id = _checkpoint_id(conn, goal_id, kind, due_on)
    with pytest.raises(ValueError, match=error):
        edit_checkpoint_target(conn, goal_id, checkpoint_id, value, today)
    assert [c["target_value"] for c in _weights(conn, goal_id, DEC1)] == TARGETS


def test_an_edit_names_a_checkpoint_of_that_goal(conn: sqlite3.Connection) -> None:
    goal_id = _planned(conn)
    other = _planned(conn)
    with pytest.raises(LookupError):
        edit_checkpoint_target(conn, other, _checkpoint_id(conn, goal_id, "weight", "2027-01-31"), 2040, DEC1)
