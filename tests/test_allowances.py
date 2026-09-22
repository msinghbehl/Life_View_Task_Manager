"""Allowance: entity, bound Version, Entry log, Pauses and the folded
reads (ticket 24). Every test is shaped (logs, versions, as-of date) ->
figure -- no mocking, no intermediate "state" beyond inserting rows."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

import pytest

from core.allowance_log import (
    add_pause,
    best_streak,
    check_breach,
    current_streak,
    pace,
    period_outcomes_for,
    remaining,
    shields_held,
    void_pause,
)
from core.allowances import (
    AllowancePeriod,
    Direction,
    bound_versions_for,
    change_direction,
    change_period,
    correct_bound,
    create_allowance,
    delete_allowance,
    get_allowance,
    supersede_bound,
)
from core.db import connect
from core.entries import create_entry, void_entry
from core.period_outcomes import RawOutcome, fold_period_outcomes
from core.units import Unit
from core.sources import Source


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _cap(
    conn: sqlite3.Connection,
    start: date,
    bound: int = 2000,
    period: AllowancePeriod = AllowancePeriod.DAY,
    unit: Unit = Unit.CALORIES,
    name: str = "Calories",
) -> int:
    return create_allowance(conn, _area_id(conn), name, Direction.CAP, period, unit, bound, start)


def _floor(
    conn: sqlite3.Connection,
    start: date,
    bound: int = 100,
    period: AllowancePeriod = AllowancePeriod.DAY,
    unit: Unit = Unit.GRAMS,
    name: str = "Protein",
) -> int:
    return create_allowance(conn, _area_id(conn), name, Direction.FLOOR, period, unit, bound, start)


# ---------------------------------------------------------------------------
# create_allowance
# ---------------------------------------------------------------------------


class TestCreateAllowance:
    def test_creates_a_cap_with_its_first_bound_version(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        row = get_allowance(conn, allowance_id)
        assert row["direction"] == "cap"
        assert row["period"] == "day"
        assert row["unit"] == "CALORIES"
        assert row["archived_from"] is None
        assert row["best_streak"] == 0

        [version] = bound_versions_for(conn, allowance_id)
        assert version["amount"] == 2000
        assert version["effective_from"] == start.isoformat()

    def test_creates_a_floor(self, conn: sqlite3.Connection):
        allowance_id = _floor(conn, date(2026, 8, 1), bound=100)
        assert get_allowance(conn, allowance_id)["direction"] == "floor"

    def test_rejects_empty_name(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_allowance(
                conn, _area_id(conn), "  ", Direction.CAP, AllowancePeriod.DAY,
                Unit.CALORIES, 2000, date(2026, 8, 1),
            )

    def test_rejects_unknown_area(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_allowance(
                conn, 999_999, "Calories", Direction.CAP, AllowancePeriod.DAY,
                Unit.CALORIES, 2000, date(2026, 8, 1),
            )

    def test_rejects_a_non_int_bound_amount(self, conn: sqlite3.Connection):
        with pytest.raises(TypeError):
            create_allowance(
                conn, _area_id(conn), "Calories", Direction.CAP, AllowancePeriod.DAY,
                Unit.CALORIES, 20.5, date(2026, 8, 1),  # type: ignore[arg-type]
            )

    def test_get_allowance_or_raise_rejects_unknown_id(self, conn: sqlite3.Connection):
        from core.allowances import get_allowance_or_raise

        with pytest.raises(ValueError):
            get_allowance_or_raise(conn, 999_999)

    def test_abstinence_is_expressible_as_cap_zero(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1), bound=0, unit=Unit.COUNT, name="No alcohol")
        assert bound_versions_for(conn, allowance_id)[0]["amount"] == 0


class TestArchiveAndDelete:
    def test_archive_sets_archived_from(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        from core.allowances import archive_allowance

        archive_allowance(conn, allowance_id, date(2026, 9, 1))
        assert get_allowance(conn, allowance_id)["archived_from"] == "2026-09-01"

    def test_delete_soft_deletes(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        delete_allowance(conn, allowance_id)
        assert get_allowance(conn, allowance_id)["deleted_at"] is not None

    def test_delete_never_hard_deletes(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        before = conn.execute("SELECT COUNT(*) FROM allowance").fetchone()[0]
        delete_allowance(conn, allowance_id)
        after = conn.execute("SELECT COUNT(*) FROM allowance").fetchone()[0]
        assert before == after


# ---------------------------------------------------------------------------
# Refused edits -- direction and period
# ---------------------------------------------------------------------------


class TestRefusedEdits:
    def test_change_direction_is_always_refused(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        with pytest.raises(ValueError, match="(?i)archive"):
            change_direction(conn, allowance_id, Direction.FLOOR)

    def test_change_period_is_always_refused(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        with pytest.raises(ValueError, match="(?i)archive"):
            change_period(conn, allowance_id, AllowancePeriod.MONTH)


# ---------------------------------------------------------------------------
# Entry -- M2M, unit check, never against zero Allowances
# ---------------------------------------------------------------------------


class TestCreateEntry:
    def test_rejects_zero_allowances(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_entry(conn, 1200, Unit.USD, date(2026, 8, 1), [], today=date(2026, 8, 1), source=Source.SCRIPT)

    def test_one_entry_moves_two_allowances_fully_not_fractionally(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 1)
        frivolous = create_allowance(
            conn, _area_id(conn), "Frivolous", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 20000, start,
        )
        takeaways = create_allowance(
            conn, _area_id(conn), "Takeaways", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 5000, start,
        )
        create_entry(conn, 1200, Unit.USD, start, [frivolous, takeaways], today=start, source=Source.SCRIPT)

        assert remaining(conn, frivolous, start) == 20000 - 1200
        assert remaining(conn, takeaways, start) == 5000 - 1200

    def test_voiding_moves_both_allowances_back(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        frivolous = create_allowance(
            conn, _area_id(conn), "Frivolous", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 20000, start,
        )
        takeaways = create_allowance(
            conn, _area_id(conn), "Takeaways", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 5000, start,
        )
        entry_id = create_entry(conn, 1200, Unit.USD, start, [frivolous, takeaways], today=start, source=Source.SCRIPT)
        void_entry(conn, entry_id, today=start)

        assert remaining(conn, frivolous, start) == 20000
        assert remaining(conn, takeaways, start) == 5000

    def test_rejects_mismatched_unit(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1), unit=Unit.CALORIES)
        with pytest.raises(ValueError):
            create_entry(
                conn, 1200, Unit.USD, date(2026, 8, 1), [allowance_id], today=date(2026, 8, 1), source=Source.SCRIPT
            )

    def test_rejects_unknown_allowance_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            create_entry(conn, 500, Unit.CALORIES, date(2026, 8, 1), [999_999], today=date(2026, 8, 1), source=Source.SCRIPT)

    def test_rejects_a_non_int_amount(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        with pytest.raises(TypeError):
            create_entry(
                conn, 12.5, Unit.CALORIES, date(2026, 8, 1),  # type: ignore[arg-type]
                [allowance_id], today=date(2026, 8, 1), source=Source.SCRIPT,
            )

    def test_void_entry_rejects_unknown_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            void_entry(conn, 999_999, today=date(2026, 8, 1))


# ---------------------------------------------------------------------------
# Remaining / Pace / Breach
# ---------------------------------------------------------------------------


class TestRemaining:
    def test_remaining_is_bound_minus_consumed_for_a_cap(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        assert remaining(conn, allowance_id, start) == 1500

    def test_remaining_reads_correctly_for_a_floor_too(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        create_entry(conn, 40, Unit.GRAMS, start, [allowance_id], today=start, source=Source.SCRIPT)
        assert remaining(conn, allowance_id, start) == 60  # still need 60g

    def test_remaining_goes_negative_and_keeps_counting_past_a_breach(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        assert remaining(conn, allowance_id, start) == -500
        create_entry(conn, 1000, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        assert remaining(conn, allowance_id, start) == -1500

    def test_only_entries_within_the_period_count(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        next_day = start + timedelta(days=1)
        create_entry(conn, 500, Unit.CALORIES, next_day, [allowance_id], today=next_day, source=Source.SCRIPT)
        assert remaining(conn, allowance_id, start) == 1500
        assert remaining(conn, allowance_id, next_day) == 1500


class TestPace:
    def test_pace_is_absent_for_a_daily_allowance(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1), period=AllowancePeriod.DAY)
        assert pace(conn, allowance_id, date(2026, 8, 1)) is None

    def test_pace_is_remaining_over_days_left_for_a_monthly_allowance(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 1)
        allowance_id = create_allowance(
            conn, _area_id(conn), "Frivolous", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 3000, start,
        )
        # As of Aug 29: 3 days left in a 31-day month (29,30,31).
        result = pace(conn, allowance_id, date(2026, 8, 29))
        assert result == Fraction(3000, 3)
        assert isinstance(result, Fraction)

    def test_pace_never_affects_check_breach(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = create_allowance(
            conn, _area_id(conn), "Frivolous", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 100, start,
        )
        create_entry(conn, 50, Unit.USD, start, [allowance_id], today=start, source=Source.SCRIPT)
        # Pace is deep negative-looking-fine territory is irrelevant --
        # only remaining < 0 triggers a breach, and it hasn't yet.
        assert pace(conn, allowance_id, start) is not None
        assert check_breach(conn, allowance_id, start) is False


class TestCheckBreach:
    def test_cap_breaches_the_moment_it_is_crossed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 1500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        assert check_breach(conn, allowance_id, start) is False
        create_entry(conn, 600, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        assert check_breach(conn, allowance_id, start) is True

    def test_a_floor_never_breaches_mid_period(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        # Zero contributed so far -- deep "under" for a Floor, but a
        # Floor has no mid-period event at all.
        assert check_breach(conn, allowance_id, start) is False


# ---------------------------------------------------------------------------
# period_outcomes_for -- met/failed/paused, and the Cap-backfill-revokes
# -a-fake-met case
# ---------------------------------------------------------------------------


class TestPeriodOutcomes:
    def test_cap_under_bound_closes_met(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 1500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.MET]

    def test_cap_over_bound_closes_failed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.FAILED]

    def test_floor_reached_closes_met(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        create_entry(conn, 120, Unit.GRAMS, start, [allowance_id], today=start, source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.MET]

    def test_floor_unmet_closes_failed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        create_entry(conn, 40, Unit.GRAMS, start, [allowance_id], today=start, source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.FAILED]

    def test_nothing_consumed_closes_met_trivially_under_a_cap(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.MET]

    def test_a_cap_backfill_revokes_a_fake_met(self, conn: sqlite3.Connection):
        """CONTEXT.md "Backfill": logging a late Entry into an
        already-closed Cap period can turn a trivial `met` into a real
        `failed` -- it runs in reverse, revoking a fake win."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        as_of = start + timedelta(days=1)
        assert period_outcomes_for(conn, allowance_id, as_of) == [RawOutcome.MET]

        # Backfill: forgot to log a large lunch from that closed day.
        create_entry(conn, 2500, Unit.CALORIES, start, [allowance_id], today=as_of, source=Source.SCRIPT)
        assert period_outcomes_for(conn, allowance_id, as_of) == [RawOutcome.FAILED]

    def test_todays_period_is_never_included(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        raw = period_outcomes_for(conn, allowance_id, start)
        assert raw == []

    def test_archived_periods_are_not_due(self, conn: sqlite3.Connection):
        from core.allowances import archive_allowance

        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        archive_allowance(conn, allowance_id, start + timedelta(days=2))
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=5))
        # Only the two days starting before archived_from are due
        # (08-01, 08-02); 08-03 onward is not due at all.
        assert raw == [RawOutcome.MET, RawOutcome.MET]

    def test_paused_unmet_period_closes_paused_not_failed(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        add_pause(conn, allowance_id, start, start, today=start + timedelta(days=1), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.PAUSED]

    def test_paused_but_met_period_closes_met(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        create_entry(conn, 150, Unit.GRAMS, start, [allowance_id], today=start, source=Source.SCRIPT)
        add_pause(conn, allowance_id, start, start, today=start + timedelta(days=1), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.MET]


# ---------------------------------------------------------------------------
# Supersede boundary and the day-weighted blend
# ---------------------------------------------------------------------------


class TestCorrectBoundErrors:
    def test_rejects_an_unknown_version_id(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        with pytest.raises(ValueError):
            correct_bound(conn, allowance_id, 999_999, 1000, today=date(2026, 8, 1))

    def test_rejects_a_non_int_amount(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        [version] = bound_versions_for(conn, allowance_id)
        with pytest.raises(TypeError):
            correct_bound(
                conn, allowance_id, version["id"], 12.5, today=date(2026, 8, 1)  # type: ignore[arg-type]
            )


class TestWeekPeriodAllowance:
    def test_a_weekly_cap_folds_over_the_calendar_week(self, conn: sqlite3.Connection):
        start = date(2026, 8, 2)  # a Sunday -- calendar week start
        allowance_id = create_allowance(
            conn, _area_id(conn), "Weekly spend", Direction.CAP, AllowancePeriod.WEEK,
            Unit.USD, 5000, start,
        )
        # `today` is the day the Entry is logged, so it cannot precede
        # `occurred_on` -- this used to pass `today=start` for an Entry two
        # days later, which `create_entry` now refuses as a future date
        # (matching `log_completion`/`add_reading`). The subject of the test
        # is the weekly fold, which is unaffected.
        create_entry(
            conn, 3000, Unit.USD, start + timedelta(days=2), [allowance_id],
            today=start + timedelta(days=2), source=Source.SCRIPT,
        )
        assert remaining(conn, allowance_id, start + timedelta(days=3)) == 2000
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=8))
        assert raw == [RawOutcome.MET]


class TestSupersedeAndBlend:
    def test_supersede_lands_the_day_after_today_never_today(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2400, period=AllowancePeriod.MONTH)
        supersede_bound(conn, allowance_id, 2100, today=date(2026, 8, 14))
        versions = bound_versions_for(conn, allowance_id)
        assert versions[-1]["effective_from"] == "2026-08-15"

    def test_a_3pm_tightening_fires_no_breach_for_earlier_consumption(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2400, period=AllowancePeriod.MONTH)
        create_entry(conn, 2200, Unit.CALORIES, date(2026, 8, 14), [allowance_id], today=date(2026, 8, 14), source=Source.SCRIPT)
        supersede_bound(conn, allowance_id, 2100, today=date(2026, 8, 14))
        # As-of the edit day itself, the OLD bound (2400) still applies.
        assert check_breach(conn, allowance_id, date(2026, 8, 14)) is False

    def test_a_spanning_period_yields_exactly_one_verdict_from_the_blend(
        self, conn: sqlite3.Connection
    ):
        """The ticket's own worked arithmetic: a 30-day April, Cap
        tightened 2400 -> 2100 on the 15th (14 days old, 16 days new)."""
        start = date(2026, 4, 1)
        allowance_id = _cap(conn, start, bound=2400, period=AllowancePeriod.MONTH)
        # Tighten mid-April: edit_day=14 -> effective 4/15, 14 days at
        # 2400, 16 days at 2100 across April's 30 days.
        supersede_bound(conn, allowance_id, 2100, today=date(2026, 4, 14))
        # Consume exactly 2240 (the blended bound) across April -- must
        # close MET as a single verdict, not FAILED against 2100 nor
        # trivially MET against 2400.
        create_entry(
            conn, 2240, Unit.CALORIES, date(2026, 4, 1), [allowance_id], today=date(2026, 5, 1), source=Source.SCRIPT
        )
        raw = period_outcomes_for(conn, allowance_id, date(2026, 5, 1))
        assert raw == [RawOutcome.MET]

        # One calorie over the blend must fail the whole period -- proof
        # there is exactly one verdict, not two.
        allowance_id_2 = _cap(conn, start, bound=2400, period=AllowancePeriod.MONTH)
        supersede_bound(conn, allowance_id_2, 2100, today=date(2026, 4, 14))
        create_entry(
            conn, 2241, Unit.CALORIES, date(2026, 4, 1), [allowance_id_2], today=date(2026, 5, 1), source=Source.SCRIPT
        )
        raw_2 = period_outcomes_for(conn, allowance_id_2, date(2026, 5, 1))
        assert raw_2 == [RawOutcome.FAILED]


# ---------------------------------------------------------------------------
# Correction vs Backfill -- best_streak asymmetry
# ---------------------------------------------------------------------------


class TestCorrectionVsBackfillBestStreak:
    def test_backfill_never_lowers_best_streak(self, conn: sqlite3.Connection):
        """A Floor, not a Cap: an un-logged day genuinely fails (a Cap
        with nothing consumed trivially closes MET, which would not
        exercise a real reset here)."""
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=50)
        for offset in range(5):
            d = start + timedelta(days=offset)
            create_entry(conn, 60, Unit.GRAMS, d, [allowance_id], today=d + timedelta(days=1), source=Source.SCRIPT)
        assert best_streak(conn, allowance_id, start + timedelta(days=5)) == 5

        # Day 5 left un-logged -- a real failure, resetting the streak
        # (no shield yet: the first milestone is 10). Days 6-9 clean.
        for offset in range(6, 10):
            d = start + timedelta(days=offset)
            create_entry(conn, 60, Unit.GRAMS, d, [allowance_id], today=d + timedelta(days=1), source=Source.SCRIPT)

        best_mid = best_streak(conn, allowance_id, start + timedelta(days=10))
        assert best_mid == 5  # never fell below the earlier peak

        # Backfill day 5 -- logging late reconnects the whole run and
        # must never lower best_streak, only ever hold or raise it.
        d5 = start + timedelta(days=5)
        create_entry(conn, 60, Unit.GRAMS, d5, [allowance_id], today=start + timedelta(days=10), source=Source.SCRIPT)
        best_after_backfill = best_streak(conn, allowance_id, start + timedelta(days=10))
        assert best_after_backfill == 10  # rose -- never fell
        assert best_after_backfill >= best_mid

    def test_correction_may_lower_best_streak(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        for offset in range(5):
            d = start + timedelta(days=offset)
            create_entry(conn, 1900, Unit.CALORIES, d, [allowance_id], today=d + timedelta(days=1), source=Source.SCRIPT)
        assert best_streak(conn, allowance_id, start + timedelta(days=5)) == 5

        [version] = bound_versions_for(conn, allowance_id)
        # Correct the bound down below what was actually eaten -- it
        # was never really 2000, it was mistyped and should have been
        # 1000. Every one of those five days now fails in retrospect.
        correct_bound(conn, allowance_id, version["id"], 1000, today=start + timedelta(days=5))
        assert best_streak(conn, allowance_id, start + timedelta(days=5)) == 0

    def test_correction_vs_backfill_side_by_side(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_a = _cap(conn, start, bound=2000, name="A")
        allowance_b = _cap(conn, start, bound=2000, name="B")

        for offset in range(3):
            d = start + timedelta(days=offset)
            create_entry(conn, 1500, Unit.CALORIES, d, [allowance_a], today=d + timedelta(days=1), source=Source.SCRIPT)
            create_entry(conn, 1500, Unit.CALORIES, d, [allowance_b], today=d + timedelta(days=1), source=Source.SCRIPT)
        assert best_streak(conn, allowance_a, start + timedelta(days=3)) == 3
        assert best_streak(conn, allowance_b, start + timedelta(days=3)) == 3

        # allowance_a: Backfill a 4th clean day, logged late. `today` is
        # deliberately the day right after the 4th day, so the fold
        # covers exactly days 0-3 and not additional trivially-met days
        # beyond it (a Cap with nothing logged closes MET, so folding
        # further out would manufacture extra streak unrelated to this
        # scenario) -- `as_of_date` below matches that same boundary for
        # the same reason.
        d3 = start + timedelta(days=3)
        create_entry(conn, 1500, Unit.CALORIES, d3, [allowance_a], today=start + timedelta(days=4), source=Source.SCRIPT)
        assert best_streak(conn, allowance_a, start + timedelta(days=4)) == 4  # rose, never fell

        # allowance_b: Correction lowers the bound below what was
        # consumed, retroactively failing all 3 recorded days.
        [version_b] = bound_versions_for(conn, allowance_b)
        correct_bound(conn, allowance_b, version_b["id"], 1000, today=start + timedelta(days=3))
        assert best_streak(conn, allowance_b, start + timedelta(days=3)) == 0  # fell -- Correction allows it


# ---------------------------------------------------------------------------
# Bug fix regressions: voiding is Correction-shaped, and `best_streak()`
# self-heals against the fold rather than trusting the stored column.
# ---------------------------------------------------------------------------


class TestBestStreakBugFixes:
    def test_voiding_an_entry_that_was_propping_up_best_streak_lowers_it(
        self, conn: sqlite3.Connection
    ):
        """Reproduces Bug 1(a) on the Allowance side: voiding an Entry
        asserts it should never have counted at all -- a Correction-
        shaped claim (LVTM-0025) -- so it must be allowed to lower
        `best_streak`, not merely hold it via `max(stored, fold)`. Uses
        a Floor, not a Cap: a Cap with nothing consumed trivially closes
        MET, which would not exercise a real failure here."""
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=50)
        as_of = start + timedelta(days=10)
        entry_ids = [
            create_entry(conn, 60, Unit.GRAMS, start + timedelta(days=offset), [allowance_id], today=as_of, source=Source.SCRIPT)
            for offset in range(10)
        ]
        assert best_streak(conn, allowance_id, as_of) == 10

        # Void the middle day's satisfying Entry: this splits the run of
        # 10 into a 5-day run (days 0-4) and a 4-day run (days 6-9), so
        # the true best is 5 -- well below the old high-water mark of 10.
        void_entry(conn, entry_ids[5], today=as_of)

        assert current_streak(conn, allowance_id, as_of) == 4  # days 6-9
        # The old (buggy) code routed this through `_advance_best_streak`
        # (`max(stored, fold)`), which can only hold or raise -- it would
        # have left this at 10, a number no future fold can reproduce.
        assert best_streak(conn, allowance_id, as_of) == 5

    def test_best_streak_reflects_a_streak_earned_with_no_write_ever_triggering_an_update(
        self, conn: sqlite3.Connection
    ):
        """Reproduces Bug 1(b): a Cap Allowance that never has a single
        Entry logged against it earns `met` purely by *absence*, so
        `_advance_best_streak` is never called at all -- there is no
        write for it to hang off of. The stored column sits at 0
        forever; a read must fold fresh rather than trust it."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)  # zero Entries, ever

        row = get_allowance(conn, allowance_id)
        assert row["best_streak"] == 0  # no write has ever touched this column

        as_of = start + timedelta(days=31)
        assert current_streak(conn, allowance_id, as_of) == 31
        assert best_streak(conn, allowance_id, as_of) == 31

    def test_allowance_best_streak_self_heals_after_a_same_day_entry_with_no_further_write(
        self, conn: sqlite3.Connection
    ):
        """Reproduces Bug 1(c) on the Allowance side: an Entry logged the
        same day as its own (single-day) period cannot see that period
        close yet, so the write-time `_advance_best_streak` call folds
        an empty sequence and the stored column never advances."""
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=50)
        create_entry(conn, 60, Unit.GRAMS, start, [allowance_id], today=start, source=Source.SCRIPT)

        row = get_allowance(conn, allowance_id)
        assert row["best_streak"] == 0  # the stored column truly never advanced

        # No further write ever happens. Once the day has genuinely
        # closed, a bare read must recompute the fold fresh.
        as_of = start + timedelta(days=1)
        assert current_streak(conn, allowance_id, as_of) == 1
        assert best_streak(conn, allowance_id, as_of) == 1

    def test_voiding_a_pause_that_was_propping_up_best_streak_lowers_it(
        self, conn: sqlite3.Connection
    ):
        """`void_pause` must also route through the Correction path: an
        un-voided Pause holding a period `paused` (never `failed`) can
        prop up `best_streak` the same way an un-voided Entry can."""
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=50)
        as_of = start + timedelta(days=6)
        create_entry(conn, 60, Unit.GRAMS, start, [allowance_id], today=as_of, source=Source.SCRIPT)  # day 0: met
        pause_id = add_pause(
            conn, allowance_id, start + timedelta(days=1), start + timedelta(days=4), today=as_of, source=Source.SCRIPT)
        create_entry(
            conn, 60, Unit.GRAMS, start + timedelta(days=5), [allowance_id], today=as_of, source=Source.SCRIPT
        )  # day 5: met
        assert current_streak(conn, allowance_id, as_of) == 2
        assert best_streak(conn, allowance_id, as_of) == 2

        # Voiding the pause re-folds days 1-4 as real failures, so the
        # streak resets mid-run -- the true best falls from 2 to 1.
        void_pause(conn, allowance_id, pause_id, today=as_of)
        assert current_streak(conn, allowance_id, as_of) == 1
        assert best_streak(conn, allowance_id, as_of) == 1


# ---------------------------------------------------------------------------
# Bug 2: a weekly/monthly Allowance created mid-period must survive its
# first period closing, not raise once the calendar rolls over.
# ---------------------------------------------------------------------------


class TestPartialFirstPeriod:
    def test_monthly_allowance_created_mid_month_does_not_raise_once_its_first_period_closes(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 15)  # created mid-month, not on a boundary
        allowance_id = create_allowance(
            conn, _area_id(conn), "Mid-month Cap", Direction.CAP, AllowancePeriod.MONTH,
            Unit.USD, 1000, start,
        )
        create_entry(conn, 200, Unit.USD, start, [allowance_id], today=start, source=Source.SCRIPT)

        # Before this fix, any `as_of_date` past August's close raised
        # `ValueError: no version in force as of ...` from
        # `core.versions.resolve_as_of`, because the full calendar month
        # (Aug 1-31) was judged against a bound that only existed from
        # Aug 15 onward.
        as_of = date(2026, 9, 5)
        raw = period_outcomes_for(conn, allowance_id, as_of)
        # Judged against the full bound over the shortened Aug 15-31
        # window: 200 <= 1000, so the partial first period is MET.
        assert raw == [RawOutcome.MET]
        assert current_streak(conn, allowance_id, as_of) == 1
        assert best_streak(conn, allowance_id, as_of) == 1

    def test_weekly_allowance_created_mid_week_does_not_raise_once_its_first_period_closes(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 5)  # a Wednesday, not the Sunday week-start
        allowance_id = create_allowance(
            conn, _area_id(conn), "Mid-week Cap", Direction.CAP, AllowancePeriod.WEEK,
            Unit.USD, 500, start,
        )
        create_entry(conn, 100, Unit.USD, start, [allowance_id], today=start, source=Source.SCRIPT)

        as_of = start + timedelta(days=10)  # past the calendar week's close
        raw = period_outcomes_for(conn, allowance_id, as_of)
        assert raw == [RawOutcome.MET]
        assert current_streak(conn, allowance_id, as_of) == 1

    def test_day_period_allowance_is_unaffected_by_the_partial_first_period_fix(
        self, conn: sqlite3.Connection
    ):
        """Control case: a `day`-period Allowance's first period *is*
        its creation day, so `period.start == creation_date` always and
        the trim is a no-op. Never raised before this fix either."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id], today=start, source=Source.SCRIPT)
        as_of = start + timedelta(days=1)
        raw = period_outcomes_for(conn, allowance_id, as_of)
        assert raw == [RawOutcome.MET]


# ---------------------------------------------------------------------------
# Bug 3: a soft-deleted Allowance must reject new writes
# ---------------------------------------------------------------------------


class TestSoftDeletedAllowanceRejectsWrites:
    def test_create_entry_after_delete_raises(self, conn: sqlite3.Connection):
        allowance_id = _cap(conn, date(2026, 8, 1))
        delete_allowance(conn, allowance_id)
        with pytest.raises(ValueError, match="(?i)soft-deleted"):
            create_entry(
                conn, 500, Unit.CALORIES, date(2026, 8, 1), [allowance_id], today=date(2026, 8, 1), source=Source.SCRIPT
            )

    def test_add_pause_after_delete_raises(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start)
        delete_allowance(conn, allowance_id)
        with pytest.raises(ValueError, match="(?i)soft-deleted"):
            add_pause(conn, allowance_id, start, start, today=start, source=Source.SCRIPT)

    def test_supersede_bound_after_delete_raises(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        delete_allowance(conn, allowance_id)
        with pytest.raises(ValueError, match="(?i)soft-deleted"):
            supersede_bound(conn, allowance_id, 1000, today=start)


# ---------------------------------------------------------------------------
# Pauses -- overlapping, nested, open-ended, voided
# ---------------------------------------------------------------------------


class TestAllowancePauses:
    def test_a_second_holiday_does_not_erase_the_first(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        first = add_pause(conn, allowance_id, start, start, today=start + timedelta(days=3), source=Source.SCRIPT)
        second_day = start + timedelta(days=2)
        add_pause(conn, allowance_id, second_day, second_day, today=start + timedelta(days=3), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=3))
        assert raw == [RawOutcome.PAUSED, RawOutcome.FAILED, RawOutcome.PAUSED]
        void_pause(conn, allowance_id, first, today=start + timedelta(days=3))
        raw_after = period_outcomes_for(conn, allowance_id, start + timedelta(days=3))
        assert raw_after == [RawOutcome.FAILED, RawOutcome.FAILED, RawOutcome.PAUSED]

    def test_open_ended_pause_covers_every_period_from_its_start(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=100)
        add_pause(conn, allowance_id, start, None, today=start + timedelta(days=5), source=Source.SCRIPT)
        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=5))
        assert all(o is RawOutcome.PAUSED for o in raw)

    def test_rejects_paused_until_before_paused_from(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start)
        with pytest.raises(ValueError):
            add_pause(conn, allowance_id, start, start - timedelta(days=1), today=start, source=Source.SCRIPT)

    def test_void_pause_rejects_unknown_pause_id(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start)
        with pytest.raises(ValueError):
            void_pause(conn, allowance_id, 999_999, today=start)

    def test_void_pause_rejects_double_void(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start)
        pause_id = add_pause(conn, allowance_id, start, start, today=start, source=Source.SCRIPT)
        void_pause(conn, allowance_id, pause_id, today=start)
        with pytest.raises(ValueError):
            void_pause(conn, allowance_id, pause_id, today=start)


class TestAllowanceCurrentStreak:
    def test_current_streak_reflects_consecutive_met_periods(self, conn: sqlite3.Connection):
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        for offset in range(4):
            d = start + timedelta(days=offset)
            create_entry(conn, 500, Unit.CALORIES, d, [allowance_id], today=start + timedelta(days=4), source=Source.SCRIPT)
        assert current_streak(conn, allowance_id, start + timedelta(days=4)) == 4


# ---------------------------------------------------------------------------
# Shield pool separation between Habit and Allowance
# ---------------------------------------------------------------------------


def test_allowance_shield_pool_is_independent_of_a_habit_failure(conn: sqlite3.Connection):
    """A blown calorie day can never burn the shield protecting a gym
    streak, and vice versa (CONTEXT.md "Shield") -- proven here by
    building both to the same streak length and showing an Allowance
    failure never touches the Habit's shield count."""
    from core.habit_log import log_completion
    from core.habit_log import shields_held as habit_shields_held
    from core.habits import ScheduleKind, create_habit

    start = date(2026, 8, 1)
    habit_id = create_habit(
        conn, _area_id(conn), "Gym", ScheduleKind.WEEKDAY_SET, start, weekdays=set(range(7))
    )
    for offset in range(10):
        d = start + timedelta(days=offset)
        log_completion(conn, habit_id, d, today=start + timedelta(days=10), source=Source.SCRIPT)
    assert habit_shields_held(conn, habit_id, start + timedelta(days=10)) == 1

    allowance_id = _cap(conn, start, bound=2000)
    over_day = start + timedelta(days=1)
    create_entry(conn, 3000, Unit.CALORIES, over_day, [allowance_id], today=over_day + timedelta(days=1), source=Source.SCRIPT)
    assert shields_held(conn, allowance_id, over_day + timedelta(days=1)) == 0
    # The Habit's shield is completely untouched by the Allowance's
    # failure.
    assert habit_shields_held(conn, habit_id, start + timedelta(days=10)) == 1


# ---------------------------------------------------------------------------
# Bug A fix regression: `create_entry` must never leave a durable phantom
# `entry` row after reporting failure -- de-duplicated `allowance_ids` plus
# one atomic `with conn:` write for the `entry` + every `entry_allowance`
# row.
# ---------------------------------------------------------------------------


class TestCreateEntryAtomicity:
    def test_duplicate_allowance_id_counts_once_not_twice(self, conn: sqlite3.Connection):
        """A caller naming the same Allowance twice (plausible if two
        different resolved names collapse to one underlying row) must
        be a harmless no-op, not a crash from `entry_allowance`'s
        `(entry_id, allowance_id)` primary key rejecting the repeat."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        entry_id = create_entry(
            conn, 500, Unit.CALORIES, start, [allowance_id, allowance_id], today=start, source=Source.SCRIPT
        )
        links = conn.execute(
            "SELECT allowance_id FROM entry_allowance WHERE entry_id = ?", (entry_id,)
        ).fetchall()
        assert [row["allowance_id"] for row in links] == [allowance_id]  # once, not twice
        assert remaining(conn, allowance_id, start) == 1500  # 2000 - 500, counted once

    def test_duplicate_allowance_id_leaves_no_phantom_entry_after_disk_reopen(
        self, conn: sqlite3.Connection, db_path: Path
    ):
        """Reproduces the original bug directly. Before the fix, the
        second `entry_allowance` INSERT for a duplicate id raised
        `sqlite3.IntegrityError` *after* the `entry` row had already
        been inserted with no transaction wrapper, leaving the
        connection mid-transaction; the next unrelated `commit()`
        anywhere on this same connection then made the phantom `entry`
        row durable. Reopening the database file from disk -- not just
        re-querying the same open connection -- is the only way that
        was ever actually caught, so this test does the same."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        create_entry(conn, 500, Unit.CALORIES, start, [allowance_id, allowance_id], today=start, source=Source.SCRIPT)

        # A later, wholly unrelated commit on this same connection --
        # exactly what made the phantom durable before this fix.
        conn.execute("SELECT 1")
        conn.commit()

        reopened = connect(db_path)
        try:
            count = reopened.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"]
            assert count == 1  # exactly the one legitimate Entry -- no phantom
        finally:
            reopened.close()

    def test_a_genuine_failure_mid_write_leaves_the_connection_clean_and_inserts_nothing(
        self, conn: sqlite3.Connection, db_path: Path
    ):
        """One real Allowance id plus one nonexistent one must fail
        (rejected before any row is written) and leave the connection
        in a clean, non-broken-transaction state -- not mid-transaction
        with a dangling `entry` row waiting for some unrelated future
        `commit()` to make it durable."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)
        nonexistent_id = allowance_id + 9999

        with pytest.raises(ValueError):
            create_entry(
                conn, 500, Unit.CALORIES, start, [allowance_id, nonexistent_id], today=start, source=Source.SCRIPT
            )

        assert not conn.in_transaction

        # A later, unrelated commit on this same connection must not
        # durably persist anything left over from the failed call.
        conn.commit()
        reopened = connect(db_path)
        try:
            count = reopened.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"]
            assert count == 0
        finally:
            reopened.close()


# ---------------------------------------------------------------------------
# Bug B fix regression: `best_streak`'s date parameter means "today" --
# the caller's actual live date -- never an arbitrary historical query
# horizon. Renamed from `as_of_date` to `today`.
# ---------------------------------------------------------------------------


class TestBestStreakTodayConvention:
    def test_self_heal_still_works_when_called_with_the_actual_live_today_zero_entries(
        self, conn: sqlite3.Connection
    ):
        """Scenario (b) from the original fix round, replayed against
        the renamed keyword: a Cap Allowance that never has a single
        Entry logged against it must still self-heal when queried with
        the caller's real current date."""
        start = date(2026, 8, 1)
        allowance_id = _cap(conn, start, bound=2000)  # zero Entries, ever
        live_today = start + timedelta(days=31)
        assert best_streak(conn, allowance_id, today=live_today) == 31

    def test_self_heal_still_works_when_called_with_the_actual_live_today_same_day_write(
        self, conn: sqlite3.Connection
    ):
        """Scenario (c) from the original fix round, replayed against
        the renamed keyword: a same-day write must still self-heal once
        its period has genuinely closed, queried with the caller's real
        current date."""
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=50)
        create_entry(conn, 60, Unit.GRAMS, start, [allowance_id], today=start, source=Source.SCRIPT)
        live_today = start + timedelta(days=1)
        assert best_streak(conn, allowance_id, today=live_today) == 1

    def test_a_past_today_reports_the_live_peak_not_the_historical_truth_use_the_documented_escape_hatch_instead(
        self, conn: sqlite3.Connection
    ):
        """Names Bug B's exact failure mode as a locked-in contract, not
        a silently "fixed" behaviour: `best_streak` answers a *live*
        question, so passing a genuinely past `today` still returns the
        current stored peak (59), not the true peak as of that past
        date (4) -- which is exactly why callers with a genuine
        historical question must use the documented escape hatch,
        `period_outcomes_for` + `fold_period_outcomes`, instead of
        misusing this function's date parameter as a query horizon."""
        start = date(2026, 8, 1)
        allowance_id = _floor(conn, start, bound=50)
        for offset in range(59):
            d = start + timedelta(days=offset)
            create_entry(conn, 60, Unit.GRAMS, d, [allowance_id], today=d + timedelta(days=1), source=Source.SCRIPT)

        real_today = start + timedelta(days=59)
        past_date = start + timedelta(days=4)  # only 4 periods had closed by here

        assert best_streak(conn, allowance_id, today=real_today) == 59

        # Misusing `today` as a past query horizon still returns the
        # live stored peak -- documented, deliberate, and not this
        # function's job to prevent.
        assert best_streak(conn, allowance_id, today=past_date) == 59

        # The documented escape hatch gives the actually-correct
        # historical figure instead.
        historical = fold_period_outcomes(
            period_outcomes_for(conn, allowance_id, past_date)
        ).best_streak
        assert historical == 4
