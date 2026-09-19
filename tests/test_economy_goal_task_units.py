"""`core.economy_goal_task_units` -- 0-or-1 earned/Forgone events for a
single dated Goal or dated Task, never both, never Lost (ticket 26)."""
from __future__ import annotations

import sqlite3
from datetime import date

from core.economy_goal_task_units import fold_goal_economy, fold_task_economy
from core.goal_extensions import extend_goal
from core.goals import GoalKind, create_goal, mark_achieved, mark_missed
from core.items import Kind, complete_task, create_item
from core.xp_rates import EconomyEntityKind, set_entity_weight
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _dated_goal(conn: sqlite3.Connection, target_date: date) -> int:
    return create_goal(conn, _area_id(conn), "Run a marathon", GoalKind.DATED, target_date=target_date)


def _open_ended_goal(conn: sqlite3.Connection) -> int:
    return create_goal(conn, _area_id(conn), "Read more", GoalKind.OPEN_ENDED)


class TestGoalEconomy:
    def test_achieved_goal_earns_priced_at_achieved_date(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2027, 1, 1))
        mark_achieved(conn, goal_id, date(2026, 12, 1))

        fold = fold_goal_economy(conn, goal_id)
        assert len(fold.earned) == 1
        assert fold.earned[0].xp == 100 * 2  # base 100 x standard weight 2
        assert fold.earned[0].on == date(2026, 12, 1)
        assert fold.forgone == ()

    def test_missed_goal_forgoes_priced_at_target_date_not_missed_date(
        self, conn: sqlite3.Connection
    ):
        """Priced (and dated) at `target_date` -- the day the Goal was
        actually due -- never at `missed_at`, the day a human happened
        to click "mark missed", which could be arbitrarily later and
        would otherwise look up the wrong as-of-date rate/weight."""
        goal_id = _dated_goal(conn, date(2026, 1, 1))
        mark_missed(conn, goal_id, date(2026, 6, 15))  # acknowledged 5+ months late

        fold = fold_goal_economy(conn, goal_id)
        assert fold.earned == ()
        assert len(fold.forgone) == 1
        assert fold.forgone[0].xp == 100 * 2
        assert fold.forgone[0].on == date(2026, 1, 1)  # target_date, not missed_at

    def test_missed_goal_uses_the_weight_in_force_at_target_date_not_at_acknowledgment(
        self, conn: sqlite3.Connection
    ):
        """Reproduces the reviewed HIGH finding directly: a weight
        retune landing *between* target_date and the (much later)
        mark_missed call must not change what a Goal due before the
        retune forgoes."""
        goal_id = _dated_goal(conn, date(2025, 1, 1))
        set_entity_weight(conn, EconomyEntityKind.GOAL, goal_id, 3, date(2025, 3, 1))  # heavy, later
        mark_missed(conn, goal_id, date(2025, 6, 1))  # acknowledged after the retune

        fold = fold_goal_economy(conn, goal_id)
        assert len(fold.forgone) == 1
        assert fold.forgone[0].on == date(2025, 1, 1)
        assert fold.forgone[0].xp == 100 * 2  # standard weight in force at target_date, not heavy

    def test_overdue_but_still_active_goal_prices_zero(self, conn: sqlite3.Connection):
        """⚠️ The flagged judgment call: merely being overdue (no
        explicit mark_missed yet) must cost nothing in either fold --
        LVTM-0014's "overdue Goals... cost no XP at all"."""
        goal_id = _dated_goal(conn, date(2020, 1, 1))  # long overdue, still Active

        fold = fold_goal_economy(conn, goal_id)
        assert fold.earned == ()
        assert fold.forgone == ()

    def test_extension_never_appears_in_either_fold(self, conn: sqlite3.Connection):
        goal_id = _dated_goal(conn, date(2026, 6, 1))
        extend_goal(conn, goal_id, date(2026, 9, 1), "needed more time", date(2026, 5, 1))

        fold = fold_goal_economy(conn, goal_id)
        assert fold.earned == ()
        assert fold.forgone == ()

    def test_open_ended_goal_always_folds_to_empty(self, conn: sqlite3.Connection):
        goal_id = _open_ended_goal(conn)
        fold = fold_goal_economy(conn, goal_id)
        assert fold.earned == ()
        assert fold.forgone == ()


class TestTaskEconomy:
    def test_dateless_task_never_earns_or_forgoes(self, conn: sqlite3.Connection):
        task_id = create_item(conn, Kind.TASK, "no due date", _area_id(conn), source=Source.SCRIPT)
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))

        fold = fold_task_economy(conn, task_id, date(2026, 8, 20))
        assert fold.earned == ()
        assert fold.forgone == ()

    def test_due_date_set_before_completion_earns(self, conn: sqlite3.Connection):
        task_id = create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 8, 15), due_date_set_at=date(2026, 8, 1), source=Source.SCRIPT,
        )
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))

        fold = fold_task_economy(conn, task_id, date(2026, 8, 20))
        assert len(fold.earned) == 1
        assert fold.earned[0].xp == 5 * 2
        assert fold.earned[0].on == date(2026, 8, 10)
        assert fold.forgone == ()

    def test_same_day_set_and_complete_earns_nothing(self, conn: sqlite3.Connection):
        task_id = create_item(
            conn, Kind.TASK, "call dentist", _area_id(conn),
            due_date=date(2026, 8, 10), due_date_set_at=date(2026, 8, 10), source=Source.SCRIPT,
        )
        complete_task(conn, task_id, completed_on=date(2026, 8, 10))

        fold = fold_task_economy(conn, task_id, date(2026, 8, 20))
        assert fold.earned == ()
        assert fold.forgone == ()

    def test_late_completion_still_earns_per_the_earn_rule(self, conn: sqlite3.Connection):
        task_id = create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 8, 5), due_date_set_at=date(2026, 8, 1), source=Source.SCRIPT,
        )
        complete_task(conn, task_id, completed_on=date(2026, 8, 20))  # 15 days late

        fold = fold_task_economy(conn, task_id, date(2026, 8, 25))
        assert len(fold.earned) == 1
        assert fold.forgone == ()  # no double-count: it did get done

    def test_open_task_past_due_forgoes(self, conn: sqlite3.Connection):
        task_id = create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 8, 5), due_date_set_at=date(2026, 8, 1), source=Source.SCRIPT,
        )
        fold = fold_task_economy(conn, task_id, date(2026, 8, 10))
        assert fold.earned == ()
        assert len(fold.forgone) == 1
        assert fold.forgone[0].on == date(2026, 8, 5)

    def test_open_task_not_yet_due_prices_zero(self, conn: sqlite3.Connection):
        task_id = create_item(
            conn, Kind.TASK, "renew passport", _area_id(conn),
            due_date=date(2026, 12, 25), due_date_set_at=date(2026, 8, 1), source=Source.SCRIPT,
        )
        fold = fold_task_economy(conn, task_id, date(2026, 8, 10))
        assert fold.earned == ()
        assert fold.forgone == ()

    def test_idea_and_note_never_price(self, conn: sqlite3.Connection):
        idea_id = create_item(conn, Kind.IDEA, "an idea", _area_id(conn), source=Source.SCRIPT)
        fold = fold_task_economy(conn, idea_id, date(2026, 8, 10))
        assert fold.earned == ()
        assert fold.forgone == ()
