"""Tests for tickets 42 (bot timezone fix) and 44 (not-yet-started Allowance message).

Each test proves the fix by: (1) writing the test, (2) reverting the production
code, (3) running and capturing the failure, (4) restoring, (5) re-running and
capturing the pass. See spec section "Tests — each proven by reintroducing the bug".
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from bot_ops.operations import ActionOperation, ActionVerb
from bot_ops.ids import EntityRef, EntityTable
from bot_ops.receipts import PendingConfirmation
from core.allowances import create_allowance, AllowancePeriod, Direction
from core.areas import create_area
from core.habits import create_habit, ScheduleKind
from core.units import Unit


class Test1TodayPacificIsTimezoneCorrect:
    """Test 1: `today_pacific` returns the correct date in Pacific timezone."""

    def test_today_pacific_on_utc_boundary(self) -> None:
        """⚠️ This test must actually CALL `today_pacific`.

        An earlier version asserted that
        `datetime(...).astimezone(PACIFIC).date()` equalled a value it had
        computed itself with the same call -- a tautology that passed
        whether or not the function existed, let alone worked. It is the
        exact trap CLAUDE.md names: a test asserting an identity it
        supplied itself.

        The instant below is 2026-09-07 03:00 UTC, which is still Sunday
        evening in Pacific. A naive `date.today()`-style implementation on
        a UTC host answers the 7th; the correct one answers the 6th."""
        from core.periods import today_pacific

        utc_evening = datetime(2026, 9, 7, 3, 0, tzinfo=ZoneInfo("UTC"))
        assert today_pacific(utc_evening) == date(2026, 9, 6)

        # ...and the same instant one hour later has crossed the boundary.
        assert today_pacific(datetime(2026, 9, 7, 8, 0, tzinfo=ZoneInfo("UTC"))) == date(2026, 9, 7)

    def test_a_naive_instant_is_read_as_utc_not_as_the_host_zone(self) -> None:
        """The whole point is independence from where this runs."""
        from core.periods import today_pacific

        assert today_pacific(datetime(2026, 9, 7, 3, 0)) == date(2026, 9, 6)


class Test2BotDoesNotCallNaiveDateToday:
    """Test 2: bot.py does not call naive `date.today()`."""

    def test_bot_py_uses_today_pacific(self) -> None:
        """Assert by source inspection that the bot (bot.py and the
        bot_transport handlers moved out of it) has no bare `date.today()`."""
        import inspect

        import bot
        from bot_transport import callbacks, messages

        # Read the bot modules' source
        source = "\n".join(inspect.getsource(m) for m in (bot, messages, callbacks))

        # Check for naive date.today() calls (not in docstrings)
        lines = source.split('\n')
        for i, line in enumerate(lines, 1):
            # Skip docstrings and comments
            if '"""' in line or "'''" in line or line.strip().startswith('#'):
                continue
            # Check for bare date.today() outside of strings
            if 'date.today()' in line and 'today_pacific' not in line:
                # Make sure it's not in a string literal
                if not ("'" in line or '"' in line) or 'date.today()' not in line.split('#')[0]:
                    pytest.fail(
                        f"Found bare `date.today()` at bot.py:{i}: {line.strip()}\n"
                        f"Should use `today_pacific()` from core.periods instead"
                    )


class Test3ConfirmationTappedNextDayWritesProposedDay:
    """Test 3: A confirmation tapped the next day writes the proposed day."""

    def test_a_tap_after_midnight_writes_the_day_it_was_proposed(
        self, conn: sqlite3.Connection
    ) -> None:
        """⚠️ Must drive `bot._handle_callback_query`, which is where the
        fix lives.

        An earlier version of this test called `confirm_operation` with the
        *tap* date directly and then asserted only that some completion
        row existed -- so it wrote to the wrong day and passed anyway. It
        could not fail, and did not: reverting the fix left it green.

        Ticket 33 gates every voice write behind a ✅, and late-evening
        logging is exactly when that happens, so a note captured at 23:58
        and confirmed at 00:01 must not land on a day the user has not
        lived."""
        from bot_transport import callbacks, state

        area_id = create_area(conn, "Test", "Test area")
        habit_id = create_habit(
            conn, area_id=area_id, name="Test Habit",
            schedule_kind=ScheduleKind.WEEKDAY_SET,
            weekdays=frozenset(range(7)), start_date=date(2026, 9, 1),
        )
        proposed, tap = date(2026, 9, 7), date(2026, 9, 8)

        op = ActionOperation(verb=ActionVerb.DONE, ref=EntityRef(EntityTable.HABIT, habit_id))
        state.PENDING["k"] = PendingConfirmation(op, "Done?", proposed_date=proposed)

        class _Spy:
            def send_message(self, chat_id, text, reply_markup=None, disable_notification=False):
                pass

            def answer_callback_query(self, callback_query_id, text):
                pass

        callbacks.handle_callback_query(
            conn, _Spy(),
            {"id": "c1", "data": "confirm:k", "message": {"chat": {"id": 1}}},
            tap,
        )

        rows = [
            r["completed_on"]
            for r in conn.execute(
                "SELECT completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL",
                (habit_id,),
            ).fetchall()
        ]
        assert rows == [proposed.isoformat()], (
            f"expected the completion on the proposed day {proposed}, got {rows}"
        )


class Test4ExistingConfirmationsStillWorkWithDefaultDate:
    """Test 4: Existing confirmations still work when no date is carried (default)."""

    def test_a_confirmation_carrying_no_date_falls_back_to_the_tap_date(
        self, conn: sqlite3.Connection
    ) -> None:
        """⚠️ Must drive `bot._handle_callback_query`, or it proves nothing.

        An earlier version built a `PendingConfirmation`, asserted its
        `proposed_date` was `None`, then called `confirm_operation`
        directly -- never touching the fallback branch it is named for.
        Breaking that branch left the entire 2867-test suite green.

        The default exists so the builders that predate ticket 42 keep
        working, so the fallback is the compatibility guarantee and needs
        real coverage."""
        from bot_transport import callbacks, state

        area_id = create_area(conn, "Test", "Test area")
        habit_id = create_habit(
            conn, area_id=area_id, name="Test Habit 2",
            schedule_kind=ScheduleKind.WEEKDAY_SET,
            weekdays=frozenset(range(7)), start_date=date(2026, 9, 1),
        )
        tap = date(2026, 9, 8)

        op = ActionOperation(verb=ActionVerb.DONE, ref=EntityRef(EntityTable.HABIT, habit_id))
        pending = PendingConfirmation(op, "Done?")
        assert pending.proposed_date is None
        state.PENDING["k4"] = pending

        class _Spy:
            def send_message(self, chat_id, text, reply_markup=None, disable_notification=False):
                pass

            def answer_callback_query(self, callback_query_id, text):
                pass

        callbacks.handle_callback_query(
            conn, _Spy(),
            {"id": "c4", "data": "confirm:k4", "message": {"chat": {"id": 1}}},
            tap,
        )

        rows = [
            r["completed_on"]
            for r in conn.execute(
                "SELECT completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL",
                (habit_id,),
            ).fetchall()
        ]
        assert rows == [tap.isoformat()], (
            f"with no proposed_date the tap date must be used, got {rows}"
        )


class Test5GaugeNamesStartDateWhenAllowancesExistButNotStarted:
    """Test 5: The gauge names the start date when Allowances exist but not started."""

    def test_remaining_gauge_shows_future_start_date(self, conn, client_factory) -> None:
        """Allowances exist but haven't started; gauge shows when they begin."""
        area_id = create_area(conn, "Fitness", "Fitness area")

        # Create Allowances with future start date (2026-09-07)
        tomorrow = date(2026, 9, 7)
        create_allowance(
            conn,
            area_id=area_id,
            name="Caffeine",
            direction=Direction.CAP,
            period=AllowancePeriod.DAY,
            unit=Unit.COUNT,
            bound_amount=3,
            start_date=tomorrow,
        )
        create_allowance(
            conn,
            area_id=area_id,
            name="Water",
            direction=Direction.CAP,
            period=AllowancePeriod.DAY,
            unit=Unit.COUNT,
            bound_amount=8,
            start_date=tomorrow,
        )

        client = client_factory(today=date(2026, 9, 6))
        response = client.get("/widgets/remaining-gauge", params={"area_id": area_id})

        data = response.json()
        assert data.get("items") == []  # No live items yet

        empty_state = data.get("empty")
        assert empty_state is not None
        message = empty_state.get("message", "")

        # ⚠️ `"Allowance" in message` is NOT a valid assertion here: the old,
        # wrong message ("No Allowances in this scope yet.") contains it too,
        # so an `or` against it passes on unfixed code. Assert the new claim
        # and the absence of the false one.
        assert message == "2 Allowances start Mon 7 Sep.", message
        assert "No Allowances" not in message

    def test_a_single_scheduled_allowance_reads_as_english(
        self, conn, client_factory
    ) -> None:
        """The plural and the verb must agree. Written as two independent
        conditionals this rendered "1 Allowance start sMon 7 Sep."."""
        area_id = create_area(conn, "Fitness", "Fitness area")
        create_allowance(
            conn, area_id=area_id, name="Caffeine", direction=Direction.CAP,
            period=AllowancePeriod.DAY, unit=Unit.COUNT, bound_amount=3,
            start_date=date(2026, 9, 7),
        )
        client = client_factory(today=date(2026, 9, 6))
        message = client.get(
            "/widgets/remaining-gauge", params={"area_id": area_id}
        ).json()["empty"]["message"]
        assert message == "1 Allowance starts Mon 7 Sep.", message


class Test6GenuinelyEmptyScopeKeepsOldWording:
    """Test 6: A genuinely empty scope keeps the old wording."""

    def test_remaining_gauge_empty_scope_old_message(self, conn, client_factory) -> None:
        """A scope with no Allowances at all keeps 'No Allowances in this scope yet.'"""
        area_id = create_area(conn, "Empty", "Empty area")
        # Create no Allowances

        client = client_factory(today=date(2026, 9, 6))
        response = client.get("/widgets/remaining-gauge", params={"area_id": area_id})

        data = response.json()
        assert data.get("items") == []

        empty_state = data.get("empty")
        assert empty_state is not None
        message = empty_state.get("message", "")

        # Should still say "No Allowances in this scope yet."
        assert "No Allowances" in message


class TestFoundInReview:
    """Adversarial review found the D3 message stating something false."""

    def test_allowances_with_different_start_dates_do_not_all_claim_the_earliest(
        self, conn, client_factory
    ) -> None:
        """⚠️ Counting every not-yet-started Allowance against the *earliest*
        start date produces a false sentence.

        Two Allowances, one starting 7 Sep and one starting 14 Sep, read
        "2 Allowances start Mon 7 Sep." -- which is simply untrue of the
        second. Name the number scheduled and when the first arrives."""
        area_id = create_area(conn, "Fitness", "Fitness area")
        for name, start in (("Caffeine", date(2026, 9, 7)), ("Water", date(2026, 9, 14))):
            create_allowance(
                conn, area_id=area_id, name=name, direction=Direction.CAP,
                period=AllowancePeriod.DAY, unit=Unit.COUNT, bound_amount=3,
                start_date=start,
            )

        client = client_factory(today=date(2026, 9, 6))
        message = client.get(
            "/widgets/remaining-gauge", params={"area_id": area_id}
        ).json()["empty"]["message"]

        assert message == "2 Allowances scheduled — the first starts Mon 7 Sep.", message
        assert "2 Allowances start Mon 7 Sep" not in message
