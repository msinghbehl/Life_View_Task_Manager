"""What the goal-shaping agent reasons from (ticket 168 D3; LVTM-0042).

Read-only, and every figure is a fold the app already computes: streaks,
Bests and per-period outcomes come from `core.habit_log` and
`core.allowance_log`, a Goal's current value from `core.goal_readings`.
Nothing here is stored. Each line the agent proposes must cite one of
these figures or the user's own words.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any

from core import allowance_log, habit_log
from core.allowances import bound_versions_for
from core.change_sets.fields import WEIGHTS
from core.change_sets.lines import HISTORY_KINDS
from core.change_sets.program_context import equipment_view, programs_view
from core.change_sets.requests import has_live_request
from core.change_sets.store import ChangeSet, StoredLine, get_change_set, pending_change_set
from core.economy.xp_rates import EconomyEntityKind, XpEvent, entity_weight_as_of, xp_rate_as_of
from core.goal_progress import LinkedKind, linked_entity_ids
from core.goal_readings import current_value
from core.goals import goal_status
from core.habits import parse_weekdays, schedule_versions_for
from core.items import Kind, Status
from core.period_outcomes import RawOutcome
from core.reshapes import open_reshapes
from core.standing_facts import StandingFact, get_fact, live_facts

RECENT_PERIODS = 8
RECENT_APPLIED_SETS = 10
RECENT_DAYS = 30
_OUTCOME_WORDS = {RawOutcome.MET: "met", RawOutcome.FAILED: "missed", RawOutcome.PAUSED: "paused"}
_WEIGHT_WORDS = {weight: word for word, weight in WEIGHTS.items()}


def _weight(conn: sqlite3.Connection, kind: EconomyEntityKind, entity_id: int, today: date) -> str:
    return _WEIGHT_WORDS[entity_weight_as_of(conn, kind, entity_id, today)]


def _last_periods(outcomes: list[RawOutcome]) -> dict[str, Any]:
    words = [_OUTCOME_WORDS[outcome] for outcome in outcomes[-RECENT_PERIODS:]]
    return {**{word: words.count(word) for word in ("met", "missed", "paused")}, "outcomes": words}


def _areas(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id, label FROM area_live WHERE is_unsorted = 0 ORDER BY id").fetchall()
    return [{"id": r["id"], "label": r["label"]} for r in rows]


def _xp_rates(conn: sqlite3.Connection, today: date) -> list[dict[str, Any]]:
    return [{"event": event.value, "xp": xp_rate_as_of(conn, event, today)} for event in XpEvent]


def _goal(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> dict[str, Any]:
    measure = None
    if row["measure_kind"] is not None:
        measure = {
            "unit": row["unit"], "kind": row["measure_kind"], "start": row["start_value"],
            "target": row["target_value"], "current": current_value(conn, row["id"], today=today),
        }
    return {
        "id": row["id"], "name": row["name"], "area_id": row["area_id"], "kind": row["kind"],
        "target_date": row["target_date"], "review_cadence_days": row["review_cadence_days"],
        "measure": measure, "status": goal_status(conn, row["id"]).value,
        "linked": {kind.value: linked_entity_ids(conn, row["id"], kind) for kind in
                   (LinkedKind.HABIT, LinkedKind.ALLOWANCE, LinkedKind.TASK)},
        "weight": _weight(conn, EconomyEntityKind.GOAL, row["id"], today),
    }


def _since(today: date) -> str:
    return (today - timedelta(days=RECENT_DAYS)).isoformat()


def _schedule_view(version: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": version["id"], "kind": version["schedule_kind"],
        "weekdays": sorted(parse_weekdays(version["weekdays"])) if version["weekdays"] else None,
        "n_per_week": version["n_per_week"], "effective_from": version["effective_from"],
    }


def _recent_completions(conn: sqlite3.Connection, habit_id: int, today: date) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL "
        "AND completed_on >= ? ORDER BY completed_on, id",
        (habit_id, _since(today)),
    ).fetchall()
    return [{"id": r["id"], "date": r["completed_on"]} for r in rows]


def _recent_entries(conn: sqlite3.Connection, allowance_id: int, today: date) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT e.id, e.occurred_on, e.amount FROM entry e JOIN entry_allowance ea ON ea.entry_id = e.id "
        "WHERE ea.allowance_id = ? AND e.voided_at IS NULL AND e.occurred_on >= ? ORDER BY e.occurred_on, e.id",
        (allowance_id, _since(today)),
    ).fetchall()
    return [{"id": r["id"], "date": r["occurred_on"], "amount": r["amount"]} for r in rows]


def _habit(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> dict[str, Any]:
    versions = schedule_versions_for(conn, row["id"])
    version = versions[-1]
    return {
        "id": row["id"], "name": row["name"], "area_id": row["area_id"],
        "schedule": {
            "kind": version["schedule_kind"],
            "weekdays": sorted(parse_weekdays(version["weekdays"])) if version["weekdays"] else None,
            "n_per_week": version["n_per_week"], "effective_from": version["effective_from"],
        },
        "weight": _weight(conn, EconomyEntityKind.HABIT, row["id"], today),
        "current_streak": habit_log.current_streak(conn, row["id"], today),
        "best": habit_log.best_streak(conn, row["id"], today),
        "last_periods": _last_periods(habit_log.period_outcomes_for(conn, row["id"], today)),
        "versions": [_schedule_view(v) for v in versions],
        "recent_completions": _recent_completions(conn, row["id"], today),
    }


def _allowance(conn: sqlite3.Connection, row: sqlite3.Row, today: date) -> dict[str, Any]:
    versions = bound_versions_for(conn, row["id"])
    bound = versions[-1]
    return {
        "id": row["id"], "name": row["name"], "area_id": row["area_id"],
        "direction": row["direction"], "period": row["period"], "unit": row["unit"],
        "bound": {"amount": bound["amount"], "effective_from": bound["effective_from"]},
        "archived_from": row["archived_from"],
        "weight": _weight(conn, EconomyEntityKind.ALLOWANCE, row["id"], today),
        "current_streak": allowance_log.current_streak(conn, row["id"], today),
        "best": allowance_log.best_streak(conn, row["id"], today),
        "last_periods": _last_periods(allowance_log.period_outcomes_for(conn, row["id"], today)),
        "versions": [{"id": v["id"], "amount": v["amount"], "effective_from": v["effective_from"]}
                     for v in versions],
        "recent_entries": _recent_entries(conn, row["id"], today),
    }


def _open_tasks(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT i.id, i.body, i.area_id, i.due_date, "
        "(SELECT group_concat(l.goal_id) FROM goal_link_live l "
        " WHERE l.entity_kind = ? AND l.entity_id = i.id) AS goal_ids "
        "FROM item_live i WHERE i.kind = ? AND i.status = ? ORDER BY i.id",
        (LinkedKind.TASK.value, Kind.TASK.value, Status.OPEN.value),
    ).fetchall()
    return [
        {"id": r["id"], "body": r["body"], "area_id": r["area_id"], "due_date": r["due_date"],
         "goal_ids": sorted(int(g) for g in r["goal_ids"].split(",")) if r["goal_ids"] else []}
        for r in rows
    ]


def fact_view(fact: StandingFact) -> dict[str, Any]:
    return {"id": fact.id, "statement": fact.statement, "quote": fact.quote,
            "said_on": fact.said_on.isoformat()}


def standing_facts_view(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    return [fact_view(fact) for fact in live_facts(conn)]


def _line_view(conn: sqlite3.Connection, line: StoredLine) -> dict[str, Any]:
    cited = get_fact(conn, line.reason_fact_id) if line.reason_fact_id is not None else None
    return {"position": line.position, "kind": line.kind.value, "reason": line.reason,
            "reason_source": line.reason_source.value, "selected": line.selected,
            "rewrites_history": line.kind in HISTORY_KINDS,
            "shown_impact": line.shown_impact, "cited_fact": fact_view(cited) if cited else None}


def pending_view(conn: sqlite3.Connection, change_set: ChangeSet) -> dict[str, Any]:
    """A pending set as the review screen and the agent both read it."""
    return {
        "id": change_set.id, "summary": change_set.summary, "created_at": change_set.created_at,
        "lines": [_line_view(conn, line) for line in change_set.lines],
        "approval_requested": has_live_request(conn, change_set),
    }


def _applied_sets(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id FROM change_set WHERE status IN ('applied', 'partial') ORDER BY id DESC LIMIT ?",
        (RECENT_APPLIED_SETS,),
    ).fetchall()
    sets = [get_change_set(conn, r["id"]) for r in rows]
    return [
        {"id": s.id, "summary": s.summary, "status": s.status.value, "decided_at": s.decided_at,
         "lines": [_line_view(conn, line) for line in s.lines]}
        for s in sets
    ]


def agent_context(conn: sqlite3.Connection, today: date) -> dict[str, Any]:
    pending = pending_change_set(conn)
    goals = conn.execute("SELECT * FROM goal_live ORDER BY id").fetchall()
    habits = conn.execute("SELECT * FROM habit_live ORDER BY id").fetchall()
    allowances = conn.execute(
        "SELECT * FROM allowance_live WHERE archived_from IS NULL OR archived_from > ? ORDER BY id",
        (today.isoformat(),),
    ).fetchall()
    return {
        "today": today.isoformat(),
        "areas": _areas(conn),
        "xp_rates": _xp_rates(conn, today),
        "goals": [_goal(conn, row, today) for row in goals],
        "habits": [_habit(conn, row, today) for row in habits],
        "allowances": [_allowance(conn, row, today) for row in allowances],
        "open_tasks": _open_tasks(conn),
        "standing_facts": standing_facts_view(conn),
        "pending_change_set": pending_view(conn, pending) if pending is not None else None,
        "applied_change_sets": _applied_sets(conn),
        "reshapes": [reshape.view() for reshape in open_reshapes(conn, today)],
        "programs": programs_view(conn, today),
        "equipment": equipment_view(conn),
    }
