"""Pausing one Allowance says how long it is for (ticket 86).

Asked: *"If I had to freeze just the protein and fruit serving allowance
today, how would I go about it?"* — which turned up two defects in the
per-entity `pause` path that had been there since it shipped.

⚠️ **`pause A13 2026-09-18` dropped the date and paused INDEFINITELY.**
Reproduced 3/3 against the live classifier. The prompt declared
`"argument": str or null` and never said what it meant for `pause`, so a
named end date was read as noise. One day requested, forever applied.

⚠️ And the confirmation could not tell the two apart: it read
`Pause Allowance #13 "Protein"?` either way. A ✅ that renders identically
for "today" and "forever" is not a gate.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from bot_ops.execute_actions import build_pending_confirmation
from bot_ops.ids import EntityRef, EntityTable
from bot_ops.operations import ActionOperation, ActionVerb
from core.allowance_log import AllowancePeriod, Direction
from core.allowances import create_allowance
from core.units import Unit
from core.sources import Source

TODAY = date(2026, 9, 18)


def _allowance(conn: sqlite3.Connection, name: str = "Protein") -> int:
    return create_allowance(
        conn,
        area_id=conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"],
        name=name,
        direction=Direction.FLOOR,
        period=AllowancePeriod.DAY,
        unit=Unit.GRAMS,
        bound_amount=150,
        start_date=date(2026, 9, 1),
    )


def _pause_prompt(conn: sqlite3.Connection, aid: int, argument: str | None) -> str:
    op = ActionOperation(
        verb=ActionVerb.PAUSE,
        ref=EntityRef(EntityTable.ALLOWANCE, aid),
        argument=argument,
        reason=None,
    )
    return build_pending_confirmation(conn, op, proposed_date=TODAY).prompt_text


class TestTheConfirmationStatesTheDuration:
    def test_a_dated_pause_names_its_last_day(self, conn):
        aid = _allowance(conn)
        prompt = _pause_prompt(conn, aid, "2026-09-18")
        assert "2026-09-18" in prompt
        assert "Protein" in prompt

    def test_it_says_inclusive_so_the_last_day_is_unambiguous(self, conn):
        """"until the 18th" could mean through the 18th or up to it, and
        the difference is a whole day of obligations."""
        aid = _allowance(conn)
        assert "inclusive" in _pause_prompt(conn, aid, "2026-09-18")

    def test_an_open_ended_pause_says_INDEFINITELY_out_loud(self, conn):
        """⚠️ The consequential one, so it is never the quiet default. It
        is also exactly what the classifier used to produce for a request
        that named a date."""
        aid = _allowance(conn)
        prompt = _pause_prompt(conn, aid, None)
        assert "INDEFINITELY" in prompt
        assert "no end date" in prompt

    def test_the_two_prompts_are_not_interchangeable(self, conn):
        """⚠️ The actual defect, asserted directly: before this, both
        rendered the same text, so the tap could not distinguish a day off
        from a permanent stop."""
        aid = _allowance(conn)
        assert _pause_prompt(conn, aid, "2026-09-18") != _pause_prompt(conn, aid, None)


class TestTheOtherVerbsAreUnchanged:
    def test_pausing_a_habit_also_states_its_duration(self, conn):
        from core.habit_log import ScheduleKind
        from core.habits import create_habit

        hid = create_habit(
            conn,
            conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"],
            "Gym",
            ScheduleKind.WEEKDAY_SET,
            date(2026, 9, 1),
            weekdays=[0, 1, 2, 3, 4, 5, 6],
        )
        op = ActionOperation(
            verb=ActionVerb.PAUSE,
            ref=EntityRef(EntityTable.HABIT, hid),
            argument="2026-09-18",
            reason=None,
        )
        assert "2026-09-18" in build_pending_confirmation(conn, op, proposed_date=TODAY).prompt_text

    def test_delete_is_untouched(self, conn):
        """⚠️ The guard against the duration text leaking onto every verb.
        `prompt[:-1]` surgery on the wrong branch would corrupt them."""
        from core.items import Kind, create_item

        iid = create_item(
            conn, Kind.NOTE, "A note", conn.execute("SELECT id FROM area LIMIT 1").fetchone()["id"], source=Source.SCRIPT
        )
        op = ActionOperation(
            verb=ActionVerb.DELETE, ref=EntityRef(EntityTable.ITEM, iid), argument=None, reason=None
        )
        prompt = build_pending_confirmation(conn, op, proposed_date=TODAY).prompt_text
        assert prompt.endswith("?")
        assert "INDEFINITELY" not in prompt


class TestThePromptTellsTheModelWhatArgumentMeans:
    """The root cause: the classifier spec declared `"argument": str or
    null` and never said what it held for `pause`."""

    def test_the_spec_defines_argument_for_pause(self, conn):
        from bot_ops.classifier_prompt import build_prompt, load_context

        prompt = build_prompt(load_context(conn), "anything", TODAY)
        assert "LAST DAY of the pause" in prompt

    def test_it_warns_that_null_means_forever(self, conn):
        from bot_ops.classifier_prompt import build_prompt, load_context

        prompt = build_prompt(load_context(conn), "anything", TODAY)
        assert "forever, which is not what was asked" in prompt

    def test_pause_by_name_is_permitted_but_must_be_unambiguous(self, conn):
        """⚠️ Ticket 36's discrimination rule, applied here: a loose name
        must resolve to exactly one row or emit nothing, never a guess."""
        from bot_ops.classifier_prompt import build_prompt, load_context

        prompt = build_prompt(load_context(conn), "anything", TODAY)
        assert "match exactly one entry" in prompt
        assert "emit NOTHING" in prompt

    def test_pause_and_freeze_are_distinguished_for_the_model(self, conn):
        from bot_ops.classifier_prompt import build_prompt, load_context

        prompt = build_prompt(load_context(conn), "anything", TODAY)
        assert 'is not a freeze' in prompt
