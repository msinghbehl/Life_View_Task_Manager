"""Ticket 45 — a named weekday must resolve by lookup, not arithmetic.

⚠️ Nothing here asserts that the *model* resolves a date correctly. That
would be flaky and would verify the provider rather than this codebase
(the rule ticket 43 D4 established). What is deterministic — and what
these tests cover — is that the table handed to the model is correct.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from bot_ops.classifier_prompt import _day_reference_table, build_prompt, load_context


class TestTheDayTableIsCorrect:
    def test_every_row_names_the_right_weekday_for_its_date(self):
        """The whole point: the model must not have to do this itself."""
        today = date(2026, 9, 17)  # a Thursday
        for line in _day_reference_table(today).splitlines():
            iso, _, rest = line.strip().partition(" = ")
            named_day = rest.split(" (")[0]
            assert date.fromisoformat(iso).strftime("%A") == named_day, line

    def test_the_reported_case_resolves_to_the_real_tuesday(self):
        """Asked on Thursday 2026-09-17, the classifier answered 2026-09-16
        for "Tuesday" — a Wednesday. The table must say 09-15."""
        table = _day_reference_table(date(2026, 9, 17))
        assert "2026-09-15 = Tuesday (2 days ago)" in table
        assert "2026-09-16 = Wednesday (yesterday)" in table

    def test_the_span_and_today_marker(self):
        today = date(2026, 9, 17)
        lines = _day_reference_table(today, back=7, forward=7).splitlines()
        assert len(lines) == 15
        assert lines[0].strip().startswith((today - timedelta(days=7)).isoformat())
        assert lines[-1].strip().startswith((today + timedelta(days=7)).isoformat())
        assert f"{today.isoformat()} = Thursday (today)" in "\n".join(lines)

    def test_the_relative_labels(self):
        table = _day_reference_table(date(2026, 9, 17), back=3, forward=3)
        for expected in ("(yesterday)", "(tomorrow)", "(3 days ago)", "(in 3 days)"):
            assert expected in table, expected
        # ⚠️ "1 days ago"/"in 1 days" would read as a bug to anyone who saw it
        assert "1 days ago" not in table
        assert "in 1 days" not in table

    def test_it_spans_a_month_boundary(self):
        """Off-by-one month arithmetic is the classic place this breaks."""
        table = _day_reference_table(date(2026, 10, 1), back=2, forward=1)
        assert "2026-09-29 = Tuesday (2 days ago)" in table
        assert "2026-10-02 = Friday (tomorrow)" in table


class TestItIsBuiltFromTheArgument:
    def test_the_table_follows_today_not_the_wall_clock(self, conn: sqlite3.Connection):
        """⚠️ Ticket 42's lesson, applied here: a helper that reached for
        `date.today()` would make `build_prompt` depend on when it runs,
        and its own docstring promises it is pure string formatting.

        Two different `today` values must produce two different tables."""
        context = load_context(conn)
        a = build_prompt(context, "gym", date(2026, 9, 17))
        b = build_prompt(context, "gym", date(2027, 3, 2))
        assert "2026-09-15 = Tuesday" in a
        assert "2026-09-15 = Tuesday" not in b
        assert "2027-03-02 = Tuesday (today)" in b

    def test_the_prompt_tells_the_model_to_look_up_rather_than_calculate(
        self, conn: sqlite3.Connection
    ):
        prompt = build_prompt(load_context(conn), "gym", date(2026, 9, 17))
        assert "do not calculate it" in prompt.lower()
        assert "MOST RECENT" in prompt
