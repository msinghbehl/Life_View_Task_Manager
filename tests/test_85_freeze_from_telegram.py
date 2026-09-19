"""Freezing a day from Telegram (ticket 85).

> *"Can you have the Telegram bot have that functionality of when I say
> freeze today, it freezes the whole day."*

[83](../updates/shipped/83-freeze-a-day.md) built the engine and a web
control but shipped no bot command, because `freeze` is not an
`ActionVerb` and every action shape assumes an entity id.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

import pytest

from bot_ops.classifier_parse import parse_response
from bot_ops.execute import confirm_operation, execute_operations
from bot_ops.execute_freeze import build_freeze_confirmation
from bot_ops.operations import FreezeOperation
from bot_ops.receipts import PendingConfirmation, Question
from core.day_freeze import freeze_day, is_frozen
from core.sources import Source

TODAY = date(2026, 9, 18)
TOMORROW = date(2026, 9, 19)
YESTERDAY = date(2026, 9, 17)


class TestParsing:
    def test_a_freeze_parses(self, conn):
        (op,) = parse_response(
            _ctx(conn),
            json.dumps({"operations": [{"type": "freeze", "day": "2026-09-18", "freeze": True}]}),
        )
        assert isinstance(op, FreezeOperation)
        assert (op.day, op.freeze) == ("2026-09-18", True)

    def test_an_unfreeze_parses(self, conn):
        (op,) = parse_response(
            _ctx(conn),
            json.dumps({"operations": [{"type": "freeze", "day": "2026-09-18", "freeze": False}]}),
        )
        assert op.freeze is False

    def test_a_malformed_day_is_refused_at_the_boundary(self, conn):
        """CLAUDE.md: an off-list value never reaches storage."""
        with pytest.raises(ValueError):
            parse_response(
                _ctx(conn),
                json.dumps({"operations": [{"type": "freeze", "day": "today", "freeze": True}]}),
            )

    def test_a_stringy_freeze_flag_is_refused(self, conn):
        """⚠️ `"false"` is truthy in Python, and this one field is the
        whole difference between freezing a day and un-freezing it — a
        silent inversion of the act."""
        with pytest.raises(ValueError, match="must be a boolean"):
            parse_response(
                _ctx(conn),
                json.dumps(
                    {"operations": [{"type": "freeze", "day": "2026-09-18", "freeze": "false"}]}
                ),
            )


class TestItIsProposedNeverWrittenInline:
    """⚠️ `pause` on ONE entity already waits for a tap (04 D10); this
    pauses every Habit and Allowance for a day."""

    def test_nothing_is_written_until_the_tap(self, conn):
        result = execute_operations(
            conn, [FreezeOperation(day="2026-09-18", freeze=True)], TODAY
        )
        assert len(result.pending) == 1
        assert is_frozen(conn, TODAY) is False

    def test_the_tap_writes_it(self, conn):
        result = execute_operations(
            conn, [FreezeOperation(day="2026-09-18", freeze=True)], TODAY
        )
        receipt = confirm_operation(conn, result.pending[0].operation, TODAY)
        assert is_frozen(conn, TODAY) is True
        assert "frozen" in receipt.text.lower()

    def test_the_prompt_names_the_date_and_the_consequence(self, conn):
        """A ✅ that only said "Freeze?" would be the rubber stamp
        LVTM-0029 objects to."""
        pending = build_freeze_confirmation(
            conn, FreezeOperation(day="2026-09-18", freeze=True), TODAY
        )
        assert isinstance(pending, PendingConfirmation)
        assert "2026-09-18" in pending.prompt_text
        assert "no forgone" in pending.prompt_text.lower()
        assert "still earns" in pending.prompt_text.lower()

    def test_the_prompt_warns_that_tasks_are_not_covered(self, conn):
        """The one thing a user would reasonably assume and be wrong
        about."""
        pending = build_freeze_confirmation(
            conn, FreezeOperation(day="2026-09-18", freeze=True), TODAY
        )
        assert "task" in pending.prompt_text.lower()


class TestRefusalsAreSpokenNeverSilent:
    """⚠️ `bot.py`'s poller wraps `_dispatch_update` in `except Exception`,
    so a raise reaches the user as COMPLETE SILENCE — and silence after
    "freeze today" is indistinguishable from success, for an act whose
    whole effect is invisible."""

    def test_a_past_day_is_a_question_not_an_exception(self, conn):
        out = build_freeze_confirmation(
            conn, FreezeOperation(day="2026-09-17", freeze=True), TODAY
        )
        assert isinstance(out, Question)
        assert "already closed" in out.text

    def test_a_refusal_never_lands_as_something_tappable(self, conn):
        """⚠️ It must reach `questions`, not `pending`. Queued as a
        proposal it would offer a ✅ that could only fail."""
        result = execute_operations(
            conn, [FreezeOperation(day="2026-09-17", freeze=True)], TODAY
        )
        assert result.pending == []
        assert len(result.questions) == 1

    def test_freezing_an_already_frozen_day_is_a_question(self, conn):
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        out = build_freeze_confirmation(
            conn, FreezeOperation(day="2026-09-18", freeze=True), TODAY
        )
        assert isinstance(out, Question)
        assert "already frozen" in out.text

    def test_un_freezing_what_is_not_frozen_is_a_question(self, conn):
        out = build_freeze_confirmation(
            conn, FreezeOperation(day="2026-09-18", freeze=False), TODAY
        )
        assert isinstance(out, Question)
        assert "nothing to undo" in out.text


class TestTomorrowAndUndo:
    def test_a_future_day_is_offered(self, conn):
        out = build_freeze_confirmation(
            conn, FreezeOperation(day="2026-09-19", freeze=True), TODAY
        )
        assert isinstance(out, PendingConfirmation)
        assert "2026-09-19" in out.prompt_text

    def test_unfreeze_round_trips(self, conn):
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)
        result = execute_operations(
            conn, [FreezeOperation(day="2026-09-18", freeze=False)], TODAY
        )
        confirm_operation(conn, result.pending[0].operation, TODAY)
        assert is_frozen(conn, TODAY) is False

    def test_state_is_rechecked_at_confirm_time(self, conn):
        """⚠️ A proposal built yesterday and tapped today has had the world
        move underneath it, so `core` re-checks rather than trusting the
        proposal."""
        result = execute_operations(
            conn, [FreezeOperation(day="2026-09-18", freeze=True)], TODAY
        )
        freeze_day(conn, TODAY, TODAY, source=Source.SCRIPT)  # frozen by some other route meanwhile
        with pytest.raises(ValueError, match="already frozen"):
            confirm_operation(conn, result.pending[0].operation, TODAY)


def _ctx(conn: sqlite3.Connection):
    from bot_ops.classifier_prompt import load_context

    return load_context(conn)
