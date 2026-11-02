"""`core.allowance_buffer` -- the buffer Version side-table (ticket 69;
LVTM-0024) for calories that are systematically never logged. The user's
decision: the buffer COUNTS toward the verdict (`logged + buffer <=
bound`), not merely toward the drawing, so a versioned side-table is
required exactly like `allowance_bound_version`/`task_due_date_version`.

Every test is shaped (logs, buffer versions, as-of date) -> figure -- no
mocking, matching `tests/test_allowances.py`'s own convention."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

import pytest

from core.allowance_buffer import (
    buffer_versions_for,
    establish_buffer,
    resolve_buffer_as_of,
    supersede_buffer,
)
from core.allowance_log import (
    best_streak,
    check_breach,
    current_buffer,
    period_outcomes_for,
    remaining,
)
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy.allowance_units import fold_allowance_economy
from core.entries import create_entry
from core.economy.heatmap import MarkState, mark_for_day
from core.period_outcomes import RawOutcome
from core.sources import Source
from core.units import Unit


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


def _cap(
    conn: sqlite3.Connection,
    start: date,
    bound: int = 2500,
    period: AllowancePeriod = AllowancePeriod.DAY,
    name: str = "Calories",
) -> int:
    return create_allowance(
        conn, _area_id(conn), name, Direction.CAP, period, Unit.CALORIES, bound, start
    )


def _floor(conn: sqlite3.Connection, start: date, bound: int = 150) -> int:
    return create_allowance(
        conn, _area_id(conn), "Protein", Direction.FLOOR, AllowancePeriod.DAY, Unit.GRAMS, bound, start
    )


def _log(conn: sqlite3.Connection, allowance_id: int, amount: int, on: date) -> None:
    create_entry(conn, amount, Unit.CALORIES, on, [allowance_id], today=on, source=Source.SCRIPT)


# ---------------------------------------------------------------------------
# The ticket's own worked example: 2500 cap, 2180 logged, 150 buffer.
# ---------------------------------------------------------------------------


class TestRemainingCountsTheBuffer:
    def test_remaining_reads_170_not_320(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 150, start)
        _log(conn, allowance_id, 2180, start)

        assert remaining(conn, allowance_id, start) == 170

    def test_zero_buffer_allowance_is_unaffected(self, conn: sqlite3.Connection):
        """No buffer version ever established -- folds exactly as the
        pre-ticket formula (`bound - consumed`)."""
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        _log(conn, allowance_id, 2180, start)

        assert remaining(conn, allowance_id, start) == 320
        assert current_buffer(conn, allowance_id, start) == 0


class TestCrossingBoundMinusBufferIsABreach:
    def test_live_breach_fires_before_the_bound_itself_is_reached(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 150, start)

        # 2360 alone is comfortably under 2500 -- but 2360 + 150 > 2500.
        _log(conn, allowance_id, 2360, start)
        assert check_breach(conn, allowance_id, start) is True
        assert remaining(conn, allowance_id, start) == -10

    def test_closed_period_fails_even_though_logged_alone_was_under_bound(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 150, start)
        _log(conn, allowance_id, 2360, start)  # under 2500, over 2500-150

        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.FAILED]

    def test_closed_period_still_closes_met_under_the_buffered_line(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 150, start)
        _log(conn, allowance_id, 2340, start)  # 2340 + 150 = 2490 <= 2500

        raw = period_outcomes_for(conn, allowance_id, start + timedelta(days=1))
        assert raw == [RawOutcome.MET]


# ---------------------------------------------------------------------------
# As-of-the-date, never as-of-now.
# ---------------------------------------------------------------------------


class TestResolvedAsOfTheDate:
    def test_an_april_day_folds_at_marchs_buffer_not_junes(self, conn: sqlite3.Connection):
        """150 set from March, 200 set from June (via a supersede landing
        on a real boundary) -- an April period must fold against 150
        even when the fold is evaluated as of a date AFTER June's change
        (July 1). Both April 15 and July 5 log the identical 2320: under
        correct as-of-the-date resolution they diverge (April priced at
        150 closes MET, July priced at 200 closes FAILED); a buggy
        resolver that used the fold's own final `as_of_date` (July 1,
        i.e. "as-of-now" relative to the whole walk) for every period
        would price April at 200 too and wrongly fail it -- which is
        exactly the failure this test is built to catch."""
        march_1 = date(2026, 3, 1)
        allowance_id = _cap(conn, march_1, bound=2500)
        establish_buffer(conn, allowance_id, 150, march_1)

        june_10 = date(2026, 6, 10)
        supersede_buffer(conn, allowance_id, 200, june_10)

        april_15 = date(2026, 4, 15)
        july_5 = date(2026, 7, 5)
        assert resolve_buffer_as_of(conn, allowance_id, april_15) == 150
        assert resolve_buffer_as_of(conn, allowance_id, july_5) == 200

        # 2320 discriminates the two rates: 2320+150=2470 <= 2500 (MET);
        # 2320+200=2520 > 2500 (FAILED).
        _log(conn, allowance_id, 2320, april_15)
        _log(conn, allowance_id, 2320, july_5)

        as_of = date(2026, 7, 6)  # strictly after BOTH logged days
        raw = period_outcomes_for(conn, allowance_id, as_of)
        by_day = dict(
            zip(
                (march_1 + timedelta(days=i) for i in range((as_of - march_1).days)),
                raw,
            )
        )
        assert by_day[april_15] == RawOutcome.MET
        assert by_day[july_5] == RawOutcome.FAILED

    def test_live_gauge_also_resolves_as_of_the_viewed_date(self, conn: sqlite3.Connection):
        march_1 = date(2026, 3, 1)
        allowance_id = _cap(conn, march_1, bound=2500)
        establish_buffer(conn, allowance_id, 150, march_1)
        june_10 = date(2026, 6, 10)
        supersede_buffer(conn, allowance_id, 200, june_10)

        assert current_buffer(conn, allowance_id, date(2026, 4, 15)) == 150
        assert current_buffer(conn, allowance_id, date(2026, 6, 15)) == 200


# ---------------------------------------------------------------------------
# A same-effective_from double supersede keeps the LAST-written row.
# ---------------------------------------------------------------------------


class TestSameDayDoubleSupersede:
    def test_last_written_wins_on_a_tied_effective_from(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 100, start)

        # Two supersedes called with the SAME `today` land on the
        # identical `next_day_boundary(today)` -- exactly the scenario
        # `core.versions.resolve_as_of`'s own docstring calls out as
        # reachable from ordinary use (retuning twice in an afternoon).
        same_today = date(2026, 9, 10)
        supersede_buffer(conn, allowance_id, 150, same_today)
        supersede_buffer(conn, allowance_id, 175, same_today)

        versions = buffer_versions_for(conn, allowance_id)
        tied = [v["effective_from"] for v in versions[-2:]]
        assert tied[0] == tied[1]  # confirms the tie actually landed

        effective_day = date.fromisoformat(versions[-1]["effective_from"])
        assert resolve_buffer_as_of(conn, allowance_id, effective_day) == 175


# ---------------------------------------------------------------------------
# A buffer on a floor is refused outright -- nothing is written.
# ---------------------------------------------------------------------------


class TestRefusedOnAFloor:
    def test_establish_is_refused(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _floor(conn, start, bound=150)
        with pytest.raises(ValueError):
            establish_buffer(conn, allowance_id, 20, start)
        assert buffer_versions_for(conn, allowance_id) == []

    def test_supersede_is_refused_too(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _floor(conn, start, bound=150)
        with pytest.raises(ValueError):
            supersede_buffer(conn, allowance_id, 20, start)
        assert buffer_versions_for(conn, allowance_id) == []


# ---------------------------------------------------------------------------
# A Supersede lands at the next day boundary, never today.
# ---------------------------------------------------------------------------


class TestSupersedeBoundary:
    def test_supersede_lands_the_day_after_today(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 100, start)

        today = date(2026, 9, 10)
        supersede_buffer(conn, allowance_id, 200, today)
        new_version = buffer_versions_for(conn, allowance_id)[-1]
        assert new_version["effective_from"] == (today + timedelta(days=1)).isoformat()

    def test_a_same_day_tightening_fires_no_breach_for_earlier_consumption(
        self, conn: sqlite3.Connection
    ):
        """Tightening the buffer at 3pm must not fire a Breach for what
        was already logged under the OLD, smaller buffer -- the
        identical 3pm-tightening rule `allowance_bound_version` already
        follows (LVTM-0024)."""
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 50, start)
        _log(conn, allowance_id, 2440, start)  # 2440+50=2490 <= 2500, fine

        # "Tighten" the buffer up to 150 on the SAME day.
        supersede_buffer(conn, allowance_id, 150, start)

        # Still not breached today -- the new buffer isn't in force yet.
        assert check_breach(conn, allowance_id, start) is False
        assert remaining(conn, allowance_id, start) == 10  # old buffer (50) still applies: 2500-2440-50


# ---------------------------------------------------------------------------
# Establishing a second time, or superseding before establishing, both
# refuse with a clear error rather than silently doing the wrong thing.
# ---------------------------------------------------------------------------


class TestEstablishVsSupersedeMisuse:
    def test_establish_twice_is_refused(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 100, start)
        with pytest.raises(ValueError):
            establish_buffer(conn, allowance_id, 200, start)

    def test_supersede_before_any_establishment_is_refused(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        with pytest.raises(ValueError):
            supersede_buffer(conn, allowance_id, 150, start)

    def test_negative_buffer_is_refused(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        with pytest.raises(ValueError):
            establish_buffer(conn, allowance_id, -10, start)


# ---------------------------------------------------------------------------
# No buffer version at all: every fold byte-for-byte unchanged.
# ---------------------------------------------------------------------------


class TestNoBufferFoldsExactlyAsBefore:
    def test_snapshot_before_and_after_matches(self, conn: sqlite3.Connection):
        """Builds a realistic multi-day history with no buffer ever
        established, and snapshots every live-shaped figure. This is the
        regression guard for "an Allowance with no buffer version folds
        exactly as before" -- its own `today` is fixed and used
        throughout, never a wall-clock call."""
        start = date(2026, 9, 1)
        today = start + timedelta(days=10)
        allowance_id = _cap(conn, start, bound=2000)

        for offset, amount in enumerate([1500, 2200, 1800, 1999, 2001]):
            _log(conn, allowance_id, amount, start + timedelta(days=offset))

        snapshot_before = {
            "remaining": remaining(conn, allowance_id, today),
            "breach": check_breach(conn, allowance_id, today),
            "outcomes": [o.value for o in period_outcomes_for(conn, allowance_id, today)],
            "best_streak": best_streak(conn, allowance_id, today),
            "fold": [e.xp for e in fold_allowance_economy(conn, allowance_id, today).earned],
            "forgone": [e.xp for e in fold_allowance_economy(conn, allowance_id, today).forgone],
            "mark": mark_for_day(conn, start).value,
        }

        # Re-read everything a second time -- nothing here writes, so a
        # second pass must be byte-identical to the first.
        snapshot_after = {
            "remaining": remaining(conn, allowance_id, today),
            "breach": check_breach(conn, allowance_id, today),
            "outcomes": [o.value for o in period_outcomes_for(conn, allowance_id, today)],
            "best_streak": best_streak(conn, allowance_id, today),
            "fold": [e.xp for e in fold_allowance_economy(conn, allowance_id, today).earned],
            "forgone": [e.xp for e in fold_allowance_economy(conn, allowance_id, today).forgone],
            "mark": mark_for_day(conn, start).value,
        }
        assert snapshot_before == snapshot_after
        # And the expected pre-ticket values themselves, independently
        # computed: day 1 (1500) MET, day 2 (2200) FAILED, day 3 (1800)
        # MET, day 4 (1999) MET, day 5 (2001) FAILED.
        assert snapshot_before["outcomes"] == [
            "met", "failed", "met", "met", "failed",
            "met", "met", "met", "met", "met",
        ]


# ---------------------------------------------------------------------------
# The heatmap Mark moves with the verdict (LVTM-0022).
# ---------------------------------------------------------------------------


class TestHeatmapMarkMovesWithTheVerdict:
    def test_a_buffer_induced_failure_flips_the_days_mark(self, conn: sqlite3.Connection):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        _log(conn, allowance_id, 2360, start)  # under 2500 alone -> MET

        assert mark_for_day(conn, start) == MarkState.ALL_SATISFIED

        # Establishing a 150 buffer on this same day (effective
        # immediately, since it is the first-ever version) now makes
        # 2360 + 150 > 2500 -- the day's Mark must flip to NONE_MET.
        establish_buffer(conn, allowance_id, 150, start)
        assert mark_for_day(conn, start) == MarkState.NONE_MET


# ---------------------------------------------------------------------------
# The XP fold sees the same verdict period_outcomes_for produced.
# ---------------------------------------------------------------------------


class TestEconomyForgoesThroughTheBuffer:
    def test_a_buffer_induced_breach_forgoes_xp_instead_of_earning_it(
        self, conn: sqlite3.Connection
    ):
        start = date(2026, 9, 1)
        allowance_id = _cap(conn, start, bound=2500)
        establish_buffer(conn, allowance_id, 150, start)
        _log(conn, allowance_id, 2360, start)  # fails only because of the buffer

        fold = fold_allowance_economy(conn, allowance_id, start + timedelta(days=1))
        assert fold.earned == ()
        assert len(fold.forgone) == 1
        assert fold.forgone[0].on == start
