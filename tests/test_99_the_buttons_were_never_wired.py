"""A Last Call button actually answers (ticket 99).

> *"When I get the 9pm late call to either click done on the open tasks
> or skip, when I try to click on that telegram message, it always says
> confirmation expired."*

Nothing had expired. `bot._handle_callback_query` understood exactly ONE
callback vocabulary — `confirm:<uuid>` / `cancel:<uuid>`, backed by the
in-memory `_PENDING` dict — and every notifier button fell through its
`_PENDING.pop` miss to the phrase "This confirmation has expired."

`notifier_ops.messages.question_keyboard` said so in its own docstring:
a convention *"a future inbound-callback dispatcher can route on ... but
not the live Telegram inbound wiring itself"*. The dispatcher was never
written, and **nothing tested the convention**, so producer and consumer
were free to never meet.

⚠️ The failure message was the most misleading one available: it blamed
timing for wiring that could not have worked at any speed, and taught the
user their taps were too slow.
"""
from __future__ import annotations

import sqlite3
from datetime import date

import pytest

from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.habit_log import ScheduleKind
from core.habits import create_habit
from core.units import Unit
from notifier_ops.answers import answer_checkin, parse_checkin_callback
from notifier_ops.messages import (
    TELEGRAM_CALLBACK_DATA_LIMIT,
    _arguments_for,
    question_keyboard,
)

TODAY = date(2026, 9, 21)
YESTERDAY = date(2026, 9, 20)

ALL_KINDS = (
    "backfill_habit",
    "backfill_allowance",
    "review",
    "overdue_goal",
    "last_call_habit",
    "last_call_allowance",
)


def _area(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT id FROM area WHERE label = 'Personal'").fetchone()["id"]


@pytest.fixture
def habit(conn: sqlite3.Connection) -> int:
    return create_habit(
        conn, _area(conn), "Evening routine", ScheduleKind.WEEKDAY_SET,
        date(2026, 9, 1), weekdays=[0, 1, 2, 3, 4, 5, 6],
    )


@pytest.fixture
def floor(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, _area(conn), "Fruit portions", Direction.FLOOR, AllowancePeriod.DAY,
        Unit.COUNT, 2, date(2026, 9, 1),
    )


def _completions(conn: sqlite3.Connection, habit_id: int) -> list[str]:
    return [
        r["completed_on"]
        for r in conn.execute(
            "SELECT completed_on FROM habit_completion WHERE habit_id = ? AND voided_at IS NULL",
            (habit_id,),
        )
    ]


class TestProducerAndConsumerMeet:
    """⚠️ The test whose absence let this ship. `question_keyboard`
    writes the payload and `parse_checkin_callback` reads it; nothing
    asserted they agreed, so they didn't."""

    @pytest.mark.parametrize("kind", ALL_KINDS)
    def test_every_emitted_button_parses(self, kind):
        keyboard = question_keyboard(kind, "habit", 15, "2026-09-20")
        for button in keyboard.buttons:
            answer = parse_checkin_callback(button.callback_data)
            assert answer is not None, f"{button.callback_data!r} did not parse"
            assert answer.kind == kind
            assert answer.entity_id == 15
            assert answer.period_start == date(2026, 9, 20)

    @pytest.mark.parametrize("kind", ALL_KINDS)
    def test_every_argument_survives_the_round_trip(self, kind):
        keyboard = question_keyboard(kind, "allowance", 14, "2026-09-20")
        parsed = [parse_checkin_callback(b.callback_data).argument for b in keyboard.buttons]
        assert tuple(parsed) == _arguments_for(kind)

    @pytest.mark.parametrize("kind", ALL_KINDS)
    def test_every_button_fits_telegrams_budget(self, kind):
        """⚠️ Telegram rejects the whole send over 64 bytes — the push
        would not arrive at all rather than arrive unclickable."""
        for button in question_keyboard(kind, "allowance", 9999, "2026-09-20").buttons:
            assert len(button.callback_data.encode()) <= TELEGRAM_CALLBACK_DATA_LIMIT

    def test_a_malformed_payload_returns_none_rather_than_raising(self):
        """A button from an older build stays clickable in Telegram
        forever, so this is reachable in normal use."""
        assert parse_checkin_callback("checkin:last_call_habit:habit:15:done") is None
        assert parse_checkin_callback("confirm:abc123") is None
        assert parse_checkin_callback("checkin:x:habit:notanint:2026-09-20:done") is None


class TestTheReportedButton:
    """The 9pm Last Call, done / skip."""

    def test_done_logs_the_completion(self, conn, habit):
        answer = parse_checkin_callback(f"checkin:last_call_habit:habit:{habit}:2026-09-21:done")
        reply = answer_checkin(conn, answer, TODAY)
        assert _completions(conn, habit) == ["2026-09-21"]
        assert "Evening routine" in reply and "streak" in reply

    def test_skip_writes_nothing(self, conn, habit):
        """⚠️ Deliberately not a freeze. "Skip tonight" tapped at 9pm,
        once the day is visibly lost, is exactly the save-from-slip-up
        act ticket 98 refused to build — routing it to a freeze would
        hand that back through a different button."""
        answer = parse_checkin_callback(f"checkin:last_call_habit:habit:{habit}:2026-09-21:skip")
        reply = answer_checkin(conn, answer, TODAY)
        assert _completions(conn, habit) == []
        assert conn.execute("SELECT COUNT(*) c FROM habit_pause").fetchone()["c"] == 0
        assert "closes as it stands" in reply

    def test_a_floor_logs_exactly_what_is_outstanding(self, conn, floor):
        """Not a bare 1 (which would claim the button did something it
        did not) and not the full bound (which would double-count what
        was already logged)."""
        from core.entries import create_entry
        from core.sources import Source

        create_entry(conn, 1, Unit.COUNT, TODAY, (floor,), TODAY, source=Source.SCRIPT)
        answer = parse_checkin_callback(
            f"checkin:last_call_allowance:allowance:{floor}:2026-09-21:done"
        )
        answer_checkin(conn, answer, TODAY)
        from core.allowance_log import remaining

        assert remaining(conn, floor, TODAY) == 0

    def test_an_already_met_floor_writes_nothing(self, conn, floor):
        from core.entries import create_entry
        from core.sources import Source

        create_entry(conn, 2, Unit.COUNT, TODAY, (floor,), TODAY, source=Source.SCRIPT)
        before = conn.execute("SELECT COUNT(*) c FROM entry").fetchone()["c"]
        answer = parse_checkin_callback(
            f"checkin:last_call_allowance:allowance:{floor}:2026-09-21:done"
        )
        reply = answer_checkin(conn, answer, TODAY)
        assert conn.execute("SELECT COUNT(*) c FROM entry").fetchone()["c"] == before
        assert "already reached" in reply


class TestTheDateTravelsWithTheButton:
    """⚠️ Why `period_start` is in the payload at all."""

    def test_a_backfill_writes_to_the_period_it_named_not_today(self, conn, habit):
        answer = parse_checkin_callback(
            f"checkin:backfill_habit:habit:{habit}:2026-09-20:yes"
        )
        answer_checkin(conn, answer, TODAY)
        assert _completions(conn, habit) == ["2026-09-20"]

    def test_backfill_no_writes_nothing(self, conn, habit):
        answer = parse_checkin_callback(f"checkin:backfill_habit:habit:{habit}:2026-09-20:no")
        reply = answer_checkin(conn, answer, TODAY)
        assert _completions(conn, habit) == []
        assert "stays as it closed" in reply


class TestWhatCannotRideAButton:
    """⚠️ Still strictly better than "expired": the button now tells the
    truth. LVTM-0009 keeps a value-setting flow in a form, not chat."""

    def test_an_allowance_backfill_asks_for_the_amount(self, conn, floor):
        """"Yes" is not a quantity, and for a Cap the guessed figure is
        the difference between met and breached."""
        answer = parse_checkin_callback(
            f"checkin:backfill_allowance:allowance:{floor}:2026-09-20:yes"
        )
        reply = answer_checkin(conn, answer, TODAY)
        assert conn.execute("SELECT COUNT(*) c FROM entry").fetchone()["c"] == 0
        assert "How much" in reply

    @pytest.mark.parametrize("kind", ["review", "overdue_goal"])
    def test_a_date_answer_says_so_instead_of_expiring(self, conn, kind):
        answer = parse_checkin_callback(f"checkin:{kind}:goal:3:2026-09-20:extend")
        reply = answer_checkin(conn, answer, TODAY)
        assert "needs a date" in reply
        assert "expired" not in reply.lower()

    def test_an_unknown_kind_answers_rather_than_raising(self, conn):
        """⚠️ `bot.py`'s poller swallows exceptions, so a raise reaches
        the user as complete silence — indistinguishable from the bug
        being fixed."""
        answer = parse_checkin_callback("checkin:invented_kind:habit:1:2026-09-20:yes")
        assert "don't know how" in answer_checkin(conn, answer, TODAY)

    def test_a_missing_entity_answers_rather_than_raising(self, conn):
        answer = parse_checkin_callback("checkin:last_call_habit:habit:9999:2026-09-21:done")
        assert answer_checkin(conn, answer, TODAY).startswith("⚠️")
