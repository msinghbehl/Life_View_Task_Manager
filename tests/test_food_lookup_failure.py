"""A failed nutrition lookup must reach the user, never vanish.

⚠️ Found in review, not by a test. `_lookup_nutrition` originally let a
malformed model response raise. `bot.py`'s poller wraps `_dispatch_update`
in `except Exception`, logs, and advances the offset -- so the raise
reached the user as **complete silence**: no receipt, no error, nothing.

On a path used several times a day at mealtimes, silence is
indistinguishable from success. The user says "I ate a burrito", sees
nothing, and reasonably assumes it logged. That is the same family as the
false-success bug ticket 32 closed: the system asserting nothing where it
should assert something.

04 D2's rule applies -- ask instead of guessing.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.execute import execute_operations
from bot_ops.operations import FoodOperation

TODAY = date(2026, 9, 7)


def _food_op() -> FoodOperation:
    return FoodOperation(food_name="burrito", quantity="1", occurred_on="2026-09-07")


class TestAFailedLookupAsksRatherThanVanishing:
    def test_malformed_json_yields_a_question_not_an_exception(self, conn: sqlite3.Connection):
        def broken_model(_prompt: str) -> str:
            return "I'm sorry, I can't help with that."

        result = execute_operations(
            conn, [_food_op()], TODAY, call_model=broken_model
        )

        assert len(result.questions) == 1
        assert "burrito" in result.questions[0].text
        assert result.receipts == []
        assert result.pending == []

    def test_it_names_what_the_user_should_do(self, conn: sqlite3.Connection):
        result = execute_operations(
            conn, [_food_op()], TODAY, call_model=lambda _p: "{}"
        )

        text = result.questions[0].text.lower()
        assert "calories" in text and "protein" in text

    def test_nothing_is_written_when_the_lookup_fails(self, conn: sqlite3.Connection):
        execute_operations(conn, [_food_op()], TODAY, call_model=lambda _p: "garbage")

        assert conn.execute("SELECT COUNT(*) AS n FROM entry").fetchone()["n"] == 0
        assert conn.execute("SELECT COUNT(*) AS n FROM food").fetchone()["n"] == 0

    def test_a_transient_failure_is_retried_before_giving_up(self, conn: sqlite3.Connection):
        """Matches the classifier's own two-attempt shape -- a single bad
        response must not cost the user the capture."""
        calls: list[str] = []

        def flaky_model(prompt: str) -> str:
            calls.append(prompt)
            if len(calls) == 1:
                return "not json at all"
            return '{"portion": "1 burrito", "calories": 650, "protein_mg": 30000}'

        result = execute_operations(conn, [_food_op()], TODAY, call_model=flaky_model)

        assert len(calls) == 2
        assert result.questions == []
        assert len(result.pending) == 1
        assert "650" in result.pending[0].prompt_text
