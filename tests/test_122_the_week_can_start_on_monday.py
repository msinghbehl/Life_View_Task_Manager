"""The weekly Allowance boundary is versioned (ticket 122).

> *"I want to shift the allowances reset to Mon too, I want my week to be
> Mon-Sun, not Sun-Sat."*

LVTM-0008 fixed it at Sunday-start because an Allowance week "reconciles
against an external calendar ... so matching the phone's own calendar is
the consistent choice". The reasoning survives; the premise did not —
this user's week is Monday-Sunday.

⚠️ **The boundary is a fold input.** Measured on the live database
before building this, two of three Allowances got different CLOSED
verdicts under a Monday boundary:

    Weekly cap A   Sun  met met FAIL FAIL  ->  Mon  FAIL met met FAIL
    Weekly cap B   Sun  met met FAIL FAIL  ->  Mon  met met met FAIL

Streaks, XP and the heatmap all move with those. Hence a version table
rather than a changed constant (LVTM-0024).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.sources import Source
from core.units import Unit
from core.week_start import (
    MONDAY,
    SUNDAY,
    clipped_remnant,
    set_week_start,
    week_period_for,
    week_start_on,
)

SUN = date(2026, 10, 11)
MON = date(2026, 10, 12)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


class TestNothingChangesUntilItIsAskedTo:
    """⚠️ Every database before 0037 was Sunday-start. An absent row must
    mean that, not a synthetic row asserting a decision nobody made."""

    def test_no_version_means_sunday(self, conn):
        assert week_start_on(conn, SUN) == SUNDAY
        p = week_period_for(conn, SUN)
        assert (p.start, p.end) == (SUN, date(2026, 10, 17))

    def test_a_date_before_the_first_version_keeps_sunday(self, conn):
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        assert week_start_on(conn, date(2026, 9, 20)) == SUNDAY
        p = week_period_for(conn, date(2026, 9, 23))   # a Wednesday
        assert p.start.strftime("%A") == "Sunday"


class TestTheSwitch:
    def test_from_the_boundary_weeks_run_monday_to_sunday(self, conn):
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        p = week_period_for(conn, date(2026, 10, 15))   # a Thursday after
        assert (p.start, p.end) == (MON, date(2026, 10, 18))
        assert p.start.strftime("%A") == "Monday"
        assert p.end.strftime("%A") == "Sunday"

    def test_the_old_regime_is_clipped_at_the_seam(self, conn):
        """⚠️ Without clipping, the Sunday week containing Oct 11 would
        run to Oct 17 and overlap the Monday week starting Oct 12 — two
        periods claiming the same six days."""
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        p = week_period_for(conn, SUN)
        assert (p.start, p.end) == (SUN, SUN), "the remnant is one day"

    def test_the_remnant_is_flagged_rather_than_scored(self, conn):
        """A single Sunday judged against 'at most 2 per week' either
        passes meaninglessly or fails unfairly, so the caller freezes it."""
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        assert clipped_remnant(conn, SUN) is True
        assert clipped_remnant(conn, date(2026, 10, 15)) is False
        assert clipped_remnant(conn, date(2026, 10, 4)) is False   # a full old week

    def test_every_day_belongs_to_exactly_one_period(self, conn):
        """⚠️ The property the whole clipping exists for. Walked day by
        day across the seam, no day may be claimed twice or missed."""
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        seen: dict[date, tuple[date, date]] = {}
        d = date(2026, 9, 28)
        while d <= date(2026, 10, 25):
            p = week_period_for(conn, d)
            assert p.start <= d <= p.end, f"{d} outside its own period {p}"
            seen[d] = (p.start, p.end)
            d += timedelta(days=1)
        # no two periods may overlap
        spans = sorted(set(seen.values()))
        for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
            assert e1 < s2, f"{(s1,e1)} overlaps {(s2,e2)}"


class TestHistoryIsUntouched:
    """⚠️ The entire reason this is versioned."""

    def test_a_closed_sunday_week_keeps_its_verdict(self, conn):
        from core.allowance_log import period_outcomes_for
        from core.entries import create_entry

        cap = create_allowance(
            conn, _area(conn), "Weekly cap", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 1, date(2026, 9, 1),
        )
        # 2 logged on Mon 2026-10-05: inside Sun-week 10-04..10-10, and
        # inside Mon-week 10-05..10-11. Both see it, but only the Sunday
        # week is CLOSED on the 11th.
        create_entry(conn, 2, Unit.COUNT, date(2026, 10, 5), (cap,), SUN, source=Source.SCRIPT)
        before = [o.value for o in period_outcomes_for(conn, cap, SUN)]
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        after = [o.value for o in period_outcomes_for(conn, cap, SUN)]
        assert before == after, "setting a FUTURE boundary re-judged a closed week"

    def test_the_switch_only_affects_days_from_its_boundary(self, conn):
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        assert week_start_on(conn, date(2026, 10, 11)) == SUNDAY
        assert week_start_on(conn, date(2026, 10, 12)) == MONDAY


class TestTheRefusals:
    def test_an_out_of_range_weekday_is_refused(self, conn):
        with pytest.raises(ValueError, match="out of range"):
            set_week_start(conn, 7, MON, source=Source.SCRIPT)

    def test_source_is_required(self, conn):
        with pytest.raises(TypeError, match="source"):
            set_week_start(conn, MONDAY, MON)  # type: ignore[call-arg]


class TestTwoChangesResolveAsOfTheDate:
    """⚠️ Added because a mutation exposed a hole: with a SINGLE version,
    the "before the first version" guard answers every past date and
    `resolve_as_of` is never reached — so replacing it with
    `versions[-1]` (resolve as-of-NOW, which re-judges all history) left
    every test green.

    Two versions are the minimum that exercises the resolver at all."""

    def _two(self, conn: sqlite3.Connection) -> None:
        # Sunday by default -> Monday from Oct 12 -> back to Sunday from Nov 1
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        set_week_start(conn, SUNDAY, date(2026, 11, 1), source=Source.SCRIPT)

    def test_the_middle_regime_is_resolved_by_date_not_by_latest(self, conn):
        self._two(conn)
        # mid-October sits in the MONDAY regime even though the LATEST
        # version in the table says Sunday.
        assert week_start_on(conn, date(2026, 10, 15)) == MONDAY
        assert week_start_on(conn, date(2026, 11, 8)) == SUNDAY

    def test_a_period_in_the_middle_regime_runs_monday_to_sunday(self, conn):
        self._two(conn)
        p = week_period_for(conn, date(2026, 10, 15))
        assert p.start.strftime("%A") == "Monday"

    def test_the_second_seam_clips_too(self, conn):
        """The Monday regime's last period cannot run past Oct 31."""
        self._two(conn)
        p = week_period_for(conn, date(2026, 10, 28))   # Mon-week 10-26..11-01
        assert p.end == date(2026, 10, 31), "clipped at the next boundary"
        assert clipped_remnant(conn, date(2026, 10, 28)) is True

    def test_still_no_day_is_claimed_twice_across_two_seams(self, conn):
        self._two(conn)
        spans = set()
        d = date(2026, 10, 1)
        while d <= date(2026, 11, 20):
            p = week_period_for(conn, d)
            assert p.start <= d <= p.end
            spans.add((p.start, p.end))
            d += timedelta(days=1)
        ordered = sorted(spans)
        for (s1, e1), (s2, e2) in zip(ordered, ordered[1:]):
            assert e1 < s2, f"{(s1,e1)} overlaps {(s2,e2)}"


class TestTheRemnantIsNotJudgedAtAll:
    """⚠️ Added after the live switch proved the first approach wrong.

    The plan was to FREEZE the one-day remnant. It does not work:
    LVTM-0024's "met wins over paused" means a Cap with nothing logged
    closes MET whatever pause covers it, so the remnant booked a free
    week and inflated the streak anyway.

    ⚠️ And the test above (`test_the_remnant_is_flagged_rather_than_scored`)
    did not catch it, because it asserted only that `clipped_remnant`
    RETURNS True — never that any fold acted on it. A flag nobody reads
    is not a behaviour."""

    def _weekly_cap(self, conn: sqlite3.Connection) -> int:
        return create_allowance(
            conn, _area(conn), "Weekly cap", Direction.CAP, AllowancePeriod.WEEK,
            Unit.COUNT, 2, date(2026, 9, 1),
        )

    def test_a_clipped_remnant_yields_no_verdict(self, conn):
        from core.allowance_log import period_outcomes_for

        cap = self._weekly_cap(conn)
        before = [o.value for o in period_outcomes_for(conn, cap, MON)]
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        after = [o.value for o in period_outcomes_for(conn, cap, MON)]
        assert after == before, "the one-day remnant added a verdict"

    def test_freezing_it_would_NOT_have_worked(self, conn):
        """⚠️ Pinned so nobody 'simplifies' this back to a pause. A Cap
        with nothing logged is MET, and met wins over paused."""
        from core.allowance_log import add_pause, period_outcomes_for

        cap = self._weekly_cap(conn)
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        add_pause(conn, cap, SUN, SUN, SUN, "remnant", source=Source.SCRIPT)
        # With the skip in place the remnant is absent either way; the
        # point is that the PAUSE alone never suppressed it.
        from core.week_start import is_clipped, week_period_for
        row = conn.execute("SELECT * FROM allowance WHERE id = ?", (cap,)).fetchone()
        assert is_clipped(row, week_period_for(conn, SUN)) is True
        assert all(o.value != "paused" for o in period_outcomes_for(conn, cap, MON))

    def test_a_full_week_is_still_judged(self, conn):
        """⚠️ The over-correction to guard against: skipping by length
        must not swallow real weeks."""
        from core.allowance_log import period_outcomes_for

        cap = self._weekly_cap(conn)
        set_week_start(conn, MONDAY, MON, source=Source.SCRIPT)
        outcomes = period_outcomes_for(conn, cap, date(2026, 10, 26))
        assert len(outcomes) >= 5, "full weeks either side of the seam must survive"

    def test_a_month_allowance_is_never_treated_as_clipped(self, conn):
        """⚠️ A month is legitimately 28-31 days, so it cannot be told
        from a remnant by length — `is_clipped` is WEEK-only."""
        from core.week_start import is_clipped
        from core.periods import Period

        monthly = create_allowance(
            conn, _area(conn), "Monthly cap", Direction.CAP, AllowancePeriod.MONTH,
            Unit.COUNT, 2, date(2026, 9, 1),
        )
        row = conn.execute("SELECT * FROM allowance WHERE id = ?", (monthly,)).fetchone()
        feb = Period(start=date(2026, 2, 1), end=date(2026, 2, 28))
        assert is_clipped(row, feb) is False
