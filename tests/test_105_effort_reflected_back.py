"""Effort, reflected back (ticket 105, LVTM-0031).

> *"Reinforce to my mind that I am rewarding my effort not the final
> result, so that I find joy in doing these hard things."*

The system only ever spoke about failure. `build_checkin` returned `None`
on a quiet day and `build_last_call` returned `None` unless something was
at risk, so **silence meant you did well and a message meant you had
problems** — trained twice a day. The quote was already written and
already rotating; it was gated behind having something wrong.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from fractions import Fraction

import pytest

from core.effort import (
    comeback_days,
    consistency_measure,
    consistency_of,
    days_shown_up,
    throughput_change,
)
from core.habit_log import ScheduleKind, log_completion
from core.motivation import add_quote
from core.habits import create_habit
from core.sources import Source
from notifier_ops.checkin import build_checkin
from notifier_ops.last_call import build_last_call
from notifier_ops.reflection import evening_reflection, morning_reflection

TODAY = date(2026, 9, 27)
START = date(2026, 9, 1)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _daily(conn: sqlite3.Connection, name: str) -> int:
    return create_habit(
        conn, _area(conn), name, ScheduleKind.WEEKDAY_SET, START, weekdays=[0, 1, 2, 3, 4, 5, 6]
    )


def _run(conn: sqlite3.Connection, habit_id: int, days: list[date]) -> None:
    for d in days:
        log_completion(conn, habit_id, d, TODAY, source=Source.SCRIPT)


class TestAGoodDayNoLongerGetsSilence:
    """⚠️ The defect, stated directly."""

    def test_the_morning_sends_with_nothing_wrong(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(27)])
        push = build_checkin(conn, TODAY)
        assert push is not None
        assert push.question_bubbles == ()
        assert "Level" in push.trailer_bubble

    def test_the_evening_sends_with_nothing_at_risk(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(27)])
        push = build_last_call(conn, TODAY)
        assert push is not None
        assert push.question_bubbles == ()
        assert "showed up" in push.trailer_bubble

    def test_the_quote_arrives_on_a_perfect_day(self, conn):
        """⚠️ The quote was always there — 81 of them, already rotating.
        It was gated behind having problems, so a perfect morning got
        none.

        ⚠️ An earlier version of this test asserted only that the trailer
        had MORE lines than the reflection, and passed for entirely the
        wrong reason: the extra line was `best_ever_line`, not a quote at
        all, and the library in this fixture was empty. Ticket 106 found
        it by removing the derived line and watching a "quote" test fail
        with no quote involved. Assert the quote's own text."""
        add_quote(conn, "Suffer now and live the rest of your life as a champion.")
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(27)])
        trailer = build_checkin(conn, TODAY).trailer_bubble
        assert "live the rest of your life as a champion" in trailer

    def test_a_personal_best_no_longer_costs_the_quote_its_slot(self, conn):
        """⚠️ The reported bug. `pick_and_record_quote` returned
        `best_ever_line` first (07 D4), which on a long streak wins every
        single day — so the quote was structurally unreachable for
        exactly the person most likely to have earned one."""
        add_quote(conn, "There are no limits, only plateaus.")
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(27)])
        trailer = build_checkin(conn, TODAY).trailer_bubble
        assert "only plateaus" in trailer
        assert "best ever" not in trailer, "the reflection already says this, once"

    def test_day_one_of_an_empty_database_says_nothing(self, conn):
        """No history is not a reason to congratulate you for existing."""
        assert morning_reflection(conn, TODAY) == []
        assert evening_reflection(conn, TODAY) == []


class TestItCountsActsNotVerdicts:
    def test_shown_up_carries_no_denominator(self, conn):
        """⚠️ "21 days" is a record; "21 of 22" is an accusation the
        first morning after a miss, and they are one `/` apart."""
        h = _daily(conn, "Gym")
        _run(conn, h, [START, START + timedelta(days=1)])
        for line in morning_reflection(conn, TODAY):
            assert " of " not in line, line
            assert "%" not in line or "+" in line

    def test_a_missed_day_does_not_lower_the_count(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(5)])
        before = days_shown_up(conn, START, TODAY)
        # a week passes with nothing logged
        after = days_shown_up(conn, START, TODAY + timedelta(days=7))
        assert after >= before

    def test_the_reflection_never_names_a_failure(self, conn):
        """⚠️ One bubble that both praises and accuses teaches you to
        brace for the praise. The questions live in their own bubbles."""
        h = _daily(conn, "Gym")
        _run(conn, h, [START])  # then 26 days of nothing
        for line in morning_reflection(conn, TODAY):
            for word in ("missed", "failed", "broke", "behind", "lost"):
                assert word not in line.lower(), line


class TestTheEveningOnABlankDay:
    """The user's choice: point at the window, never at the day."""

    def test_it_still_sends(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START])
        lines = evening_reflection(conn, TODAY)
        assert lines, "silence would make silence carry meaning again"

    def test_it_points_at_the_window_not_the_day(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START])
        text = " ".join(evening_reflection(conn, TODAY))
        assert "shown up" in text
        assert "un-happen" in text

    def test_a_day_with_work_names_what_you_did(self, conn):
        """Specific beats generic — a list of real things is evidence,
        and evidence decays more slowly than praise."""
        a, b = _daily(conn, "Gym"), _daily(conn, "Read a few pages")
        _run(conn, a, [TODAY])
        _run(conn, b, [TODAY])
        text = " ".join(evening_reflection(conn, TODAY))
        assert "Gym" in text and "Read a few pages" in text


class TestConsistencyIsAMeasureNotAPrice:
    """⚠️ LVTM-0030 is NOT implemented. Saying "your effort is worth
    1.23×" would be a claim about XP and would be false."""

    def test_the_curve_matches_lvtm_0030(self):
        assert consistency_of(0) == Fraction(1)
        assert consistency_of(1) == Fraction(101, 100)
        assert consistency_of(21) == Fraction(101, 100) ** 21

    def test_it_caps_at_two(self):
        assert consistency_of(70) <= Fraction(2)
        assert consistency_of(5000) == Fraction(2)

    def test_the_line_never_claims_to_be_xp(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(27)])
        for line in morning_reflection(conn, TODAY):
            low = line.lower()
            if "consistency" in low or "×" in line:
                assert "xp" not in low, line
                assert "worth" not in low, line

    def test_xp_now_really_does_compound(self, conn):
        """⚠️ Replaces `test_no_xp_is_actually_scaled_by_it`, which
        asserted the opposite and whose own body said it must be deleted
        the day LVTM-0030 shipped. Ticket 59 shipped it.

        ⚠️ That test was ALSO passing for the wrong reason by then:
        `price` gained `streak_entered: int = 0`, so calling it without
        the argument gave `Consistency(0) = 1` on both sides and compared
        equal — green, while asserting something that had become false.
        The argument is passed explicitly here so the test cannot go
        quiet the same way again."""
        from core.economy_price import price
        from core.xp_rates import EconomyEntityKind

        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(20)])
        day_one = price(conn, EconomyEntityKind.HABIT, h, START, True, 0)
        day_twenty = price(conn, EconomyEntityKind.HABIT, h, START, True, 20)
        assert day_twenty > day_one
        assert day_twenty == day_one * consistency_of(20)

    def test_this_module_keeps_no_second_copy_of_the_curve(self, conn):
        """⚠️ `core.economy_price` is the one owner. A local constant
        here would drift silently the first time the curve was retuned."""
        import core.effort as effort
        from core.economy_price import consistency

        assert not hasattr(effort, "_CONSISTENCY_STEP")
        assert effort.consistency_of(33) == consistency(33)

    def test_it_is_none_before_any_streak_exists(self, conn):
        assert consistency_measure(conn, TODAY) is None


class TestLensesWithNoMaterialAreSkipped:
    def test_a_perfect_record_yields_no_comeback_line(self, conn):
        """⚠️ Someone who has never missed a day has no comeback, and the
        lens must be skipped rather than rendered blank."""
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(27)])
        assert comeback_days(conn, START, TODAY) == []
        assert all("came back" not in line for line in morning_reflection(conn, TODAY))

    def test_a_comeback_is_found_when_it_exists(self, conn):
        habits = [_daily(conn, f"H{i}") for i in range(6)]
        gap = START + timedelta(days=3)
        for h in habits:
            _run(conn, h, [START, START + timedelta(days=1), gap + timedelta(days=1)])
        assert comeback_days(conn, START, TODAY) == [gap + timedelta(days=1)]

    def test_throughput_needs_two_windows_before_it_speaks(self, conn):
        h = _daily(conn, "Gym")
        _run(conn, h, [START, START + timedelta(days=1)])
        assert throughput_change(conn, START + timedelta(days=3)) is None

    def test_throughput_compares_rates_not_totals(self, conn):
        """⚠️ A longer history would otherwise always look like
        improvement simply by containing more days."""
        h = _daily(conn, "Gym")
        _run(conn, h, [START + timedelta(days=i) for i in range(21)])
        t = throughput_change(conn, START + timedelta(days=20))
        assert t is not None and t.percent_change == 0
