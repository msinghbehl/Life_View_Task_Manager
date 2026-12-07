"""No push nags about something that is not due (ticket 88).

> *"The Telegram bot function that gives the last call for the day doesn't
> know that protein and fruit floor is frozen. I think we need to ensure
> our internal systems talk to each other, so if we freeze or change
> something, other relevant systems know that things have changed and act
> accordingly."*

⚠️ The root cause was not "Last Call forgot about pauses". It was that
`last_call` **re-implemented** "is this due tonight" instead of asking the
fold — a second copy of a rule `core` already owns, which then drifted the
moment pauses arrived. `backfill_candidates` and `period_close` were never
affected, precisely because they read `period_outcomes_for` rather than
rolling their own.

So the fix is one shared predicate (`is_paused_on`, ticket 87), and the
guard below is deliberately **structural**: it asserts the *whole notifier*
stays quiet on a frozen day, so a surface added later that re-derives
due-ness is caught here rather than in use.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from core.allowance_log import AllowancePeriod, Direction, add_pause
from core.allowances import create_allowance
from core.day_freeze import freeze_day
from core.habit_log import ScheduleKind
from core.habits import create_habit
from core.units import Unit
from notifier_ops.facts import allowance_pace_warnings
from notifier_ops.last_call import build_last_call
from core.sources import Source

# A Sunday -- the end of a week period, so weekly things are at risk too.
TODAY = date(2026, 9, 20)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"]


def _floor(conn: sqlite3.Connection, name: str, period: AllowancePeriod) -> int:
    return create_allowance(
        conn, area_id=_area(conn), name=name, direction=Direction.FLOOR,
        period=period, unit=Unit.GRAMS, bound_amount=150, start_date=date(2026, 9, 1),
    )


def _daily_habit(conn: sqlite3.Connection, name: str = "Bath") -> int:
    return create_habit(
        conn, _area(conn), name, ScheduleKind.WEEKDAY_SET, date(2026, 9, 1),
        weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


def _last_call_text(conn: sqlite3.Connection, today: date) -> str:
    """Everything the push would actually say, as one string.

    ⚠️ Asserted against the rendered bubbles rather than an internal
    candidate list: what reaches the user is the only thing that matters,
    and a name could be dropped from the text while surviving in the
    structure."""
    push = build_last_call(conn, today)
    if push is None:
        return ""
    parts = [push.context_bubble or "", *(push.question_bubbles or []), push.trailer_bubble or ""]
    return "\n".join(p if isinstance(p, str) else str(p) for p in parts)


def _names_in_last_call(conn: sqlite3.Connection, today: date) -> list[str]:
    return [_last_call_text(conn, today)]


class TestLastCall:
    def test_it_nags_about_an_unmet_floor(self, conn):
        """⚠️ Asserted FIRST so the silence below means something. A test
        that only proved quiet would pass against a Last Call that never
        fires at all."""
        _floor(conn, "Protein", AllowancePeriod.DAY)
        assert any("Protein" in n for n in _names_in_last_call(conn, TODAY))

    def test_a_paused_floor_is_left_alone(self, conn):
        aid = _floor(conn, "Protein", AllowancePeriod.DAY)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        assert not any("Protein" in n for n in _names_in_last_call(conn, TODAY))

    def test_a_paused_habit_is_left_alone(self, conn):
        from core.habit_log import add_pause as add_habit_pause

        hid = _daily_habit(conn, "Bath")
        assert any("Bath" in n for n in _names_in_last_call(conn, TODAY))
        add_habit_pause(conn, hid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        assert not any("Bath" in n for n in _names_in_last_call(conn, TODAY))

    def test_an_unpaused_neighbour_is_still_nagged(self, conn):
        """⚠️ The over-correction guard: one pause must not silence the
        whole push. Suppressing everything would be a worse bug than the
        original nagging."""
        paused = _floor(conn, "Protein", AllowancePeriod.DAY)
        _floor(conn, "Water", AllowancePeriod.DAY)
        add_pause(conn, paused, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        names = _names_in_last_call(conn, TODAY)
        assert not any("Protein" in n for n in names)
        assert any("Water" in n for n in names)

    def test_the_pause_does_not_silence_tomorrow(self, conn):
        aid = _floor(conn, "Protein", AllowancePeriod.DAY)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        assert any("Protein" in n for n in _names_in_last_call(conn, date(2026, 9, 21)))


class TestPaceWarnings:
    def test_a_paused_weekly_allowance_is_not_on_track_to_miss(self, conn):
        """There is nothing to miss. `facts` re-derived due-ness the same
        way `last_call` did, and was wrong the same way."""
        aid = _floor(conn, "Weekly protein", AllowancePeriod.WEEK)
        add_pause(conn, aid, TODAY, TODAY, TODAY, source=Source.SCRIPT)
        assert not any(
            w.entity_id == aid for w in allowance_pace_warnings(conn, TODAY)
        )


class TestTheStructuralGuard:
    """⚠️ The point of the whole ticket. On a frozen day NOTHING about a
    Habit or Allowance may be pushed — asserted against the top-level
    builders, so a surface added later that re-derives due-ness fails
    here instead of reaching the user."""

    def _populate(self, conn: sqlite3.Connection) -> None:
        _floor(conn, "Protein", AllowancePeriod.DAY)
        _floor(conn, "Water", AllowancePeriod.DAY)
        _floor(conn, "Weekly protein", AllowancePeriod.WEEK)
        _daily_habit(conn, "Bath")
        _daily_habit(conn, "Read")

    def test_without_a_freeze_there_is_plenty_to_say(self, conn):
        """The control. Without this, the frozen-day assertion could pass
        against a notifier that is simply broken."""
        self._populate(conn)
        assert _last_call_text(conn, TODAY) != ""

    def test_a_frozen_day_produces_no_last_call_at_all(self, conn):
        self._populate(conn)
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        assert build_last_call(conn, TODAY) is None

    def test_a_frozen_day_produces_no_pace_warnings_for_what_it_excuses(self, conn):
        """⚠️ Ticket 127: a frozen day excuses only DAY periods, so the
        weekly Floor is still owed this week and its Pace line is a real
        question. Only the daily ones fall silent."""
        self._populate(conn)
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        warned = [w.text for w in allowance_pace_warnings(conn, TODAY)]
        assert len(warned) == 1 and "Weekly protein" in warned[0]

    def test_a_frozen_day_does_not_change_what_the_checkin_can_ask(self, conn):
        """⚠️ The right claim about Check-in, arrived at by getting it
        wrong three times.

        Check-in is a MORNING push about the past — repairs, reviews,
        exits. Last Call is the evening "you still owe this today" push.
        Only the second is about today, so only the second may be silenced
        by today's freeze.

        The three wrong versions, each of which failed against *correct*
        behaviour:
          1. "the push never mentions a paused entity" — but the context
             bubble legitimately reports "Protein's streak broke on
             2026-09-19". Freezing today does not erase Saturday.
          2. "no question names it" — but a Backfill for 2026-09-01 is a
             repair for a day that was never frozen.
          3. comparing `build_checkin` before and after — but that builder
             RECORDS what it sent (the dedupe), so calling it twice yields
             different questions for reasons that have nothing to do with
             freezing.

        So this compares the pure candidate builder, which has no side
        effect, and asserts the freeze leaves the past alone.
        """
        from notifier_ops.backfill_candidates import backfill_candidates

        self._populate(conn)
        before = [(c.entity_table, c.entity_id, c.question_text) for c in backfill_candidates(conn, TODAY)]
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        after = [(c.entity_table, c.entity_id, c.question_text) for c in backfill_candidates(conn, TODAY)]
        assert before == after
        assert before, "the fixture must actually produce candidates, or this proves nothing"
