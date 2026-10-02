"""`core.economy_allowance_units.fold_allowance_economy` -- earned/
Forgone/loss events for a single Allowance (ticket 26), each unit
re-priced by Consistency (ticket 59; LVTM-0030)."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

from core.allowance_log import add_pause
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy_allowance_units import fold_allowance_economy
from core.economy_price import CONSISTENCY_CAP, CONSISTENCY_RATE, milestone_bonus
from core.entries import create_entry
from core.units import Unit
from core.sources import Source


def _consistency(streak_entered: int) -> Fraction:
    """Independent reimplementation of LVTM-0030's curve formula -- see
    `tests/test_economy_habit_units.py`'s own copy for why."""
    return min(CONSISTENCY_RATE**streak_entered, CONSISTENCY_CAP)


def _area_id(conn: sqlite3.Connection, label: str = "Financial") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _daily_cap(conn: sqlite3.Connection, start: date, bound: int = 2000) -> int:
    return create_allowance(
        conn, _area_id(conn), "Calories", Direction.CAP, AllowancePeriod.DAY, Unit.CALORIES, bound, start
    )


class TestAllowancePricing:
    def test_a_met_day_earns_one_unit(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        create_entry(conn, 1500, Unit.CALORIES, start, [allowance_id], start, source=Source.SCRIPT)

        fold = fold_allowance_economy(conn, allowance_id, start + timedelta(days=1))
        assert len(fold.earned) == 1
        assert fold.earned[0].xp == 5 * 2
        assert fold.earned[0].on == start
        assert fold.forgone == ()

    def test_a_breached_day_forgoes_one_unit(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], start, source=Source.SCRIPT)  # over the 2000 cap

        fold = fold_allowance_economy(conn, allowance_id, start + timedelta(days=1))
        assert fold.earned == ()
        assert len(fold.forgone) == 1
        assert fold.forgone[0].xp == 5 * 2
        assert fold.forgone[0].on == start

    def test_a_no_entry_day_is_met_for_a_cap(self, conn: sqlite3.Connection):
        """A Cap with nothing logged closes `met` -- CONTEXT.md/14 D1's
        own named case: no user write anywhere, and it still earns."""
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)

        fold = fold_allowance_economy(conn, allowance_id, start + timedelta(days=1))
        assert len(fold.earned) == 1
        assert fold.forgone == ()


class TestAllowanceShieldAndPause:
    def test_a_paused_day_earns_and_forgoes_nothing(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        add_pause(conn, allowance_id, start, start, start, source=Source.SCRIPT)
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], start, source=Source.SCRIPT)  # would breach

        fold = fold_allowance_economy(conn, allowance_id, start + timedelta(days=1))
        assert fold.earned == ()
        assert fold.forgone == ()

    def test_a_shielded_day_earns_and_forgoes_nothing(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        d = start
        for _ in range(10):
            create_entry(conn, 1500, Unit.CALORIES, d, [allowance_id], d, source=Source.SCRIPT)  # met
            d += timedelta(days=1)
        # d is now the 11th day -- breach it, a shield should absorb it.
        create_entry(conn, 2500, Unit.CALORIES, d, [allowance_id], d, source=Source.SCRIPT)

        fold = fold_allowance_economy(conn, allowance_id, d + timedelta(days=1))
        events_on_breach_day = [e for e in fold.earned + fold.forgone if e.on == d]
        assert events_on_breach_day == []


class TestAllowanceMilestoneBonus:
    def test_reaching_a_milestone_streak_awards_a_bonus(self, conn: sqlite3.Connection):
        start = date(2026, 8, 3)
        allowance_id = _daily_cap(conn, start)
        d = start
        for _ in range(10):
            create_entry(conn, 1500, Unit.CALORIES, d, [allowance_id], d, source=Source.SCRIPT)
            d += timedelta(days=1)
        last = d - timedelta(days=1)

        fold = fold_allowance_economy(conn, allowance_id, d)
        events_on_last_day = [e for e in fold.earned if e.on == last]
        assert len(events_on_last_day) == 2

        # See `test_economy_habit_units.py`'s identical test for why each
        # of the 10 days prices at its own streak-entered Consistency,
        # not flat (LVTM-0030).
        base = Fraction(5 * 2)
        banked_before_bonus = sum(base * _consistency(s) for s in range(10))
        tenth_earn = base * _consistency(9)
        expected_bonus = milestone_bonus(banked_before_bonus)
        assert sorted(e.xp for e in events_on_last_day) == sorted([tenth_earn, expected_bonus])
