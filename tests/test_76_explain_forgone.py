"""Attributing the Forgone figure (ticket 76).

⚠️ `Growth` rendered Forgone as a bare integer, so it named no entity, no
day and no reason — *"I woke up and saw 10 in forgone XP, but I have no
clue what caused this."*
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance, supersede_bound
from core.economy.explain import explain_forgone
from core.economy.fold import forgone, forgone_events
from core.entries import create_entry
from core.units import Unit
from core.sources import Source


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Fitness'").fetchone()["id"]


def _weekly_cap(conn: sqlite3.Connection, name: str, amount: int, start: date) -> int:
    return create_allowance(
        conn,
        area_id=_area(conn),
        name=name,
        direction=Direction.CAP,
        period=AllowancePeriod.WEEK,
        unit=Unit.COUNT,
        bound_amount=amount,
        start_date=start,
    )


class TestRowsAlwaysReconcile:
    """⚠️ The property that makes the breakdown trustworthy at all. A
    breakdown that can drift from its own headline is worse than no
    breakdown: it looks authoritative and is wrong."""

    def test_rows_sum_to_the_headline_figure(self, conn):
        aid = _weekly_cap(conn, "Cap", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        since, until, today = date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21)

        rows = explain_forgone(conn, since, until, today)
        assert sum(r.xp for r in rows) == forgone(conn, since, until, today)
        assert sum(r.units for r in rows) == len(forgone_events(conn, since, until, today))

    @pytest.mark.parametrize("boundary", ["since", "until"])
    def test_they_agree_with_the_event_sitting_exactly_on_the_window_edge(self, conn, boundary):
        """⚠️ The reconciliation above cannot fail on its own. Its event
        falls in the middle of the window, so flipping the headline's
        filter from `<= until` to `< until` leaves both sides unchanged
        and the test still passes — a drift guard that guards nothing.

        The event is priced at the failing period's END (2026-09-12), so
        pinning the window edge exactly there is what makes an off-by-one
        in either filter visible."""
        aid = _weekly_cap(conn, "Cap", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        edge, today = date(2026, 9, 12), date(2026, 9, 21)
        since, until = (edge, today) if boundary == "since" else (date(2026, 9, 1), edge)

        rows = explain_forgone(conn, since, until, today)
        assert sum(r.xp for r in rows) == forgone(conn, since, until, today)
        # ...and it is genuinely in the window, so this is not two zeroes
        # agreeing with each other.
        assert sum(r.xp for r in rows) > 0

    def test_no_forgone_means_no_rows(self, conn):
        aid = _weekly_cap(conn, "Cap", 5, date(2026, 9, 7))
        create_entry(conn, 1, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        rows = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert rows == []

    def test_the_window_is_respected(self, conn):
        aid = _weekly_cap(conn, "Cap", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        # A window ending before the failing period closed sees nothing.
        rows = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 8), date(2026, 9, 21))
        assert rows == []


class TestAllowanceExplanation:
    def test_it_names_the_entity_the_day_and_the_arithmetic(self, conn):
        aid = _weekly_cap(conn, "Caffeine", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        (row,) = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))

        assert row.name == "Caffeine"
        assert row.entity_kind == "allowance"
        assert row.entity_id == aid
        assert row.xp > 0
        # The arithmetic the verdict actually used, not a vague "you went over".
        assert "Logged 2" in row.headline
        assert "cap of 1" in row.headline
        assert row.period_start is not None and row.period_end is not None

    def test_an_unchanged_bound_carries_no_mid_period_note(self, conn):
        aid = _weekly_cap(conn, "Caffeine", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        (row,) = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert row.note is None

    def test_a_whole_bound_is_not_rendered_with_decimals(self, conn):
        """`cap of 1` reads as a fact; `cap of 1.00` implies a precision
        that isn't there and invites "why is it a decimal?"."""
        aid = _weekly_cap(conn, "Caffeine", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        (row,) = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert "1.00" not in row.headline


class TestTheMidPeriodBoundChange:
    """⚠️ The case that produced the report. Raising a cap mid-period does
    NOT apply in full to that period — CLAUDE.md's "a multi-day period is
    judged against the day-weighted blend" — so a user who raises a weekly
    cap 1→2 and then logs 2 still breaches, against a blend of ~1.17.
    Correct, and completely invisible without being said out loud."""

    def _setup(self, conn) -> int:
        aid = _weekly_cap(conn, "Cap", 1, date(2026, 9, 7))
        supersede_bound(conn, aid, 2, date(2026, 9, 11))  # lands 2026-09-12
        create_entry(conn, 1, Unit.COUNT, date(2026, 9, 10), [aid], date(2026, 9, 10), source=Source.SCRIPT)
        create_entry(conn, 1, Unit.COUNT, date(2026, 9, 12), [aid], date(2026, 9, 12), source=Source.SCRIPT)
        return aid

    def test_the_blend_is_explained_rather_than_left_mysterious(self, conn):
        self._setup(conn)
        (row,) = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert row.note is not None
        assert "changed mid-period" in row.note
        assert "day-weighted" in row.note

    def test_the_note_shows_the_segments_that_made_the_blend(self, conn):
        """Naming the blended number alone ("1.17") still leaves "why
        1.17?" unanswered. The segments are the answer."""
        self._setup(conn)
        (row,) = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert "1 for 5d" in row.note
        assert "2 for 1d" in row.note

    def test_the_headline_reports_the_blend_not_the_latest_bound(self, conn):
        """⚠️ The load-bearing assertion. Reporting "cap of 2" would be
        the *latest* bound and would make the breach look like a bug —
        2 logged against a cap of 2 reads as met."""
        self._setup(conn)
        (row,) = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert "Logged 2" in row.headline
        assert "cap of 1.17" in row.headline
        assert "cap of 2" not in row.headline


class TestGrouping:
    def test_units_counts_the_priced_slots_behind_one_row(self, conn):
        """An `n_per_week` Habit missing 3 of 3 emits three priced units
        for one period; three identical rows would read as three separate
        failures on three separate days."""
        aid = _weekly_cap(conn, "Cap", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        rows = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert [r.units for r in rows] == [1]

    def test_rows_are_ordered_largest_first(self, conn):
        big = _weekly_cap(conn, "Big", 1, date(2026, 9, 7))
        small = _weekly_cap(conn, "Small", 1, date(2026, 9, 7))
        conn.execute("UPDATE entity_weight SET weight = 3 WHERE entity_id = ? AND entity_kind = 'allowance'", (big,))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [big], date(2026, 9, 9), source=Source.SCRIPT)
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [small], date(2026, 9, 9), source=Source.SCRIPT)
        rows = explain_forgone(conn, date(2026, 9, 1), date(2026, 9, 21), date(2026, 9, 21))
        assert [r.xp for r in rows] == sorted((r.xp for r in rows), reverse=True)


class TestConsistencyRounding:
    """LVTM-0030: `ForgoneReason.xp` is one of the figures
    `core.economy.price.round_xp` rounds -- it must stay a plain `int`
    even once Consistency makes the underlying `PricedEvent.xp` an exact,
    non-integer `Fraction`."""

    def test_xp_is_a_rounded_int_even_under_an_escalated_streak(self, conn):
        from datetime import timedelta
        from fractions import Fraction

        from core.allowances import AllowancePeriod, Direction, create_allowance
        from core.economy.price import CONSISTENCY_CAP, CONSISTENCY_RATE, round_xp

        area_id = _area(conn)
        start = date(2026, 9, 1)
        aid = create_allowance(
            conn, area_id=area_id, name="Daily Cap", direction=Direction.CAP,
            period=AllowancePeriod.DAY, unit=Unit.COUNT, bound_amount=1, start_date=start,
        )
        # 9 met days (streak entered 0..8), then breach the 10th (streak
        # entered 9) -- high enough that rounding visibly moves the
        # figure away from the flat, un-escalated value.
        for offset in range(9):
            d = start + timedelta(days=offset)
            create_entry(conn, 1, Unit.COUNT, d, [aid], d, source=Source.SCRIPT)
        breach_day = start + timedelta(days=9)
        create_entry(conn, 2, Unit.COUNT, breach_day, [aid], breach_day, source=Source.SCRIPT)
        since, until, today = start, breach_day + timedelta(days=1), breach_day + timedelta(days=1)

        (row,) = explain_forgone(conn, since, until, today)

        consistency = min(CONSISTENCY_RATE**9, CONSISTENCY_CAP)  # streak entered = 9
        base = Fraction(5 * 2)  # allowance_period_met rate 5 x standard weight 2
        expected = round_xp(base * consistency)

        assert isinstance(row.xp, int)
        assert row.xp == expected
        assert row.xp != base  # the escalation actually moved the rounded figure


class TestWindowValidation:
    def test_an_invalid_window_is_refused_by_the_fold_it_delegates_to(self, conn):
        with pytest.raises(ValueError):
            explain_forgone(conn, date(2026, 9, 30), date(2026, 9, 1), date(2026, 9, 21))


class TestForgoneDetailRoute:
    def test_it_returns_rows_and_a_total_that_agree(self, conn, client_factory):
        aid = _weekly_cap(conn, "Caffeine", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        r = client_factory(today=date(2026, 9, 21)).get(
            "/economy/forgone-detail?since=2026-09-01&until=2026-09-21"
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["forgone_xp"] > 0
        assert sum(i["xp"] for i in body["items"]) == body["forgone_xp"]
        assert body["items"][0]["name"] == "Caffeine"
        assert "Logged 2" in body["items"][0]["headline"]

    def test_it_matches_the_lost_forgone_headline_the_page_already_shows(
        self, conn, client_factory
    ):
        """⚠️ The two endpoints feed the same card. If they could
        disagree, expanding the card would contradict the number the user
        just read on it."""
        aid = _weekly_cap(conn, "Caffeine", 1, date(2026, 9, 7))
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)
        client = client_factory(today=date(2026, 9, 21))
        q = "since=2026-09-01&until=2026-09-21"
        assert (
            client.get(f"/economy/forgone-detail?{q}").json()["forgone_xp"]
            == client.get(f"/economy/lost-forgone?{q}").json()["forgone_xp"]
        )

    def test_a_clean_window_returns_an_empty_list_not_an_error(self, conn, client_factory):
        r = client_factory(today=date(2026, 9, 21)).get(
            "/economy/forgone-detail?since=2026-09-01&until=2026-09-21"
        )
        assert r.status_code == 200
        assert r.json() == {
            "since": "2026-09-01",
            "until": "2026-09-21",
            "forgone_xp": 0,
            "items": [],
        }

    def test_a_bad_date_is_400(self, conn, client_factory):
        r = client_factory().get("/economy/forgone-detail?since=nope&until=2026-09-21")
        assert r.status_code == 400

    def test_a_future_window_is_400_not_a_silent_empty_list(self, conn, client_factory):
        """LVTM-0012: an economy report about the future is nonsensical.
        Answering `[]` would read as "nothing went wrong"."""
        r = client_factory(today=date(2026, 9, 21)).get(
            "/economy/forgone-detail?since=2026-09-01&until=2026-12-01"
        )
        assert r.status_code == 400
