"""A broken streak is announced once, not every morning (ticket 89).

> *"I am now daily getting this message of masturbation streak broke on
> sept 12, I don't want that message to be repeated daily, only once when
> the streak broke."*

⚠️ The cause is not a loop or a stuck row. `all_last_closes` reports each
entity's **most recently closed** period, and for a *weekly* Allowance
that is the same period for seven days running — so the line was
regenerated, correctly, every morning from the 13th to the 19th.

A fact repeated after it stops being news is worse than one never sent:
it reads as a system that has lost track, and it trains the reader to
skim past the bubble that matters.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.entries import create_entry
from core.units import Unit
from notifier_ops.checkin import build_checkin
from notifier_ops.facts import STREAK_BROKE_KIND, broken_streak_lines
from notifier_ops.sent import was_sent
from core.sources import Source


def _weekly_cap(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn,
        area_id=conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"],
        name="Private weekly cap",
        direction=Direction.CAP,
        period=AllowancePeriod.WEEK,
        unit=Unit.COUNT,
        bound_amount=1,
        start_date=date(2026, 9, 6),
    )


def _breach_the_week(conn: sqlite3.Connection, aid: int) -> None:
    """Two against a cap of one, inside the week 2026-09-06..12."""
    create_entry(conn, 2, Unit.COUNT, date(2026, 9, 9), [aid], date(2026, 9, 9), source=Source.SCRIPT)


def _checkin_text(conn: sqlite3.Connection, day: date) -> str:
    push = build_checkin(conn, day)
    if push is None:
        return ""
    parts = [push.context_bubble or "", *(push.question_bubbles or []), push.trailer_bubble or ""]
    return "\n".join(str(p) for p in parts)


class TestTheUnderlyingRepeat:
    def test_the_same_close_is_reported_every_day_of_the_next_week(self, conn):
        """⚠️ Asserted FIRST, on the raw builder, so the silence below is
        shown to be dedupe rather than the fact never existing. This is
        the real mechanism — `broken_streak_lines` is *supposed* to keep
        describing the last close; it is the SENDING that must not
        repeat."""
        aid = _weekly_cap(conn)
        _breach_the_week(conn, aid)
        for offset in range(1, 8):
            day = date(2026, 9, 12) + timedelta(days=offset)
            facts = broken_streak_lines(conn, day, asked_today=set())
            assert any("Private weekly cap" in f.text for f in facts), day

    def test_every_one_of_them_carries_the_same_dedupe_key(self, conn):
        """⚠️ The load-bearing property. Keyed on the closed period's
        START, so seven days produce ONE key. Keyed on `today` they would
        produce seven, and the line would still repeat daily."""
        aid = _weekly_cap(conn)
        _breach_the_week(conn, aid)
        keys = {
            broken_streak_lines(conn, date(2026, 9, 12) + timedelta(days=o), asked_today=set())[
                0
            ].dedupe_period_start
            for o in range(1, 8)
        }
        assert keys == {"2026-09-06"}


class TestTheCheckinSendsItOnce:
    """⚠️ The real sequence, established by tracing it rather than
    assuming: the FIRST morning after a break is a Backfill **question**
    (a break you are being asked to repair is not also stated as news, and
    that was always correct). The fact only appears once the question has
    been asked and deduped — and it was *that* which then repeated every
    morning for the rest of the week."""

    def test_the_first_morning_asks_rather_than_tells(self, conn):
        aid = _weekly_cap(conn)
        _breach_the_week(conn, aid)
        text = _checkin_text(conn, date(2026, 9, 13))
        assert "Was there really nothing logged" in text
        assert "streak broke" not in text

    def test_the_fact_is_stated_exactly_once_afterwards(self, conn):
        aid = _weekly_cap(conn)
        _breach_the_week(conn, aid)
        _checkin_text(conn, date(2026, 9, 13))  # day 1: the question

        said_on = [
            day
            for offset in range(2, 8)
            if "streak broke" in _checkin_text(conn, (day := date(2026, 9, 12) + timedelta(days=offset)))
        ]
        assert said_on == [date(2026, 9, 14)], f"announced on {said_on}"

    def test_it_is_recorded_against_the_closed_period(self, conn):
        aid = _weekly_cap(conn)
        _breach_the_week(conn, aid)
        _checkin_text(conn, date(2026, 9, 13))
        _checkin_text(conn, date(2026, 9, 14))
        assert was_sent(conn, STREAK_BROKE_KIND, aid, "2026-09-06") is True

    def test_a_LATER_break_is_still_announced(self, conn):
        """⚠️ The over-correction guard, and the one that matters most.
        Silencing the repeat must not silence the *next* break — a dedupe
        that swallowed every future break would be far worse than the
        daily nagging it replaced. A different period is a different key."""
        aid = _weekly_cap(conn)
        _breach_the_week(conn, aid)
        _checkin_text(conn, date(2026, 9, 13))
        _checkin_text(conn, date(2026, 9, 14))

        # Breach the following week too (2026-09-13..19).
        create_entry(conn, 2, Unit.COUNT, date(2026, 9, 16), [aid], date(2026, 9, 16), source=Source.SCRIPT)
        later = "\n".join(
            _checkin_text(conn, date(2026, 9, 20) + timedelta(days=o)) for o in range(0, 3)
        )
        assert "Private weekly cap" in later
        assert was_sent(conn, STREAK_BROKE_KIND, aid, "2026-09-13") is True
