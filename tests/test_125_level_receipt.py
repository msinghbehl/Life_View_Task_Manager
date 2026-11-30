"""Ticket 125 D4 / LVTM-0040: the bot receipt for a write that moves the Level.

The Level is a fold, so a write can lower it as well as raise it. A write
that lowers it says `Level N (was M).` on the same receipt (no emoji, no
push of its own -- LVTM-0015); one that raises it still says "Level up!";
one that leaves it alone says neither.

Mutants: drop the fall branch from `bot_ops.level_receipt.level_change_line`
(or stop calling it at either site) and the fall tests fail; drop the rise
branch and the rise tests fail; make it speak on no change and the
"neither" tests fail.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from bot_ops.execute import confirm_operation, execute_operations
from bot_ops.ids import EntityRef, EntityTable
from bot_ops.level_receipt import level_change_line
from bot_ops.operations import ActionOperation, ActionVerb, EntryOperation
from core.allowances import AllowancePeriod, Direction, create_allowance
from core.economy.level import level
from core.entries import create_entry
from core.sources import Source
from core.units import Unit

START = date(2026, 9, 1)
FITNESS = 1


def _cap(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, FITNESS, "Snacks", Direction.CAP, AllowancePeriod.DAY, Unit.COUNT, 10, START
    )


def _floor(conn: sqlite3.Connection) -> int:
    return create_allowance(
        conn, FITNESS, "Protein", Direction.FLOOR, AllowancePeriod.DAY, Unit.GRAMS, 50, START
    )


class TestTheLine:
    def test_a_fall_names_the_new_level_and_the_old(self):
        assert level_change_line(4, 3) == "Level 3 (was 4)."

    def test_a_rise_still_says_level_up(self):
        assert level_change_line(3, 4) == "🎉 Level up! You're now Level 4."

    def test_no_change_says_nothing(self):
        assert level_change_line(3, 3) is None

    def test_a_fall_carries_no_emoji(self):
        line = level_change_line(2, 1)
        assert line is not None and line.isascii()


class TestOnTheReceipt:
    def test_a_late_breaching_entry_lowers_the_level_and_says_so(self, conn):
        """Two closed met Cap days and an open one under bound read Level 1;
        logging 11 on that open day takes it to Level 0 on its own receipt."""
        cap = _cap(conn)
        today = START + timedelta(days=2)
        assert level(conn, today) == 1

        op = EntryOperation(
            amount=11, unit="COUNT", occurred_on=today.isoformat(), allowance_ids=(cap,)
        )
        result = execute_operations(conn, [op], today)

        assert level(conn, today) == 0
        assert [r.text for r in result.receipts if r.text.startswith("Level ")] == ["Level 0 (was 1)."]
        assert not any("Level up" in r.text for r in result.receipts)

    def test_a_confirmed_void_that_lowers_the_level_says_so_on_its_receipt(self, conn):
        """Three met Floor days read Level 1; voiding the first day's Entry
        breaks the run and the confirmed void's receipt carries the fall."""
        floor = _floor(conn)
        today = START + timedelta(days=3)
        entries = [
            create_entry(
                conn, 60, Unit.GRAMS, START + timedelta(days=i), [floor], today, source=Source.SCRIPT
            )
            for i in range(3)
        ]
        before = level(conn, today)
        assert before >= 1

        op = ActionOperation(verb=ActionVerb.VOID, ref=EntityRef(EntityTable.ENTRY, entries[0]))
        receipt = confirm_operation(conn, op, today)

        after = level(conn, today)
        assert after < before
        assert f"Level {after} (was {before})." in receipt.text
        assert "Level up" not in receipt.text

    def test_a_confirmed_write_that_raises_the_level_still_says_level_up(self, conn):
        floor = _floor(conn)
        today = START + timedelta(days=3)
        for i in range(2):
            create_entry(
                conn, 60, Unit.GRAMS, START + timedelta(days=i), [floor], today, source=Source.SCRIPT
            )
        before = level(conn, today)

        op = EntryOperation(
            amount=60, unit="GRAMS", occurred_on=(START + timedelta(days=2)).isoformat(),
            allowance_ids=(floor,),
        )
        receipt = confirm_operation(conn, op, today)

        after = level(conn, today)
        assert after > before
        assert f"🎉 Level up! You're now Level {after}." in receipt.text

    def test_a_write_that_leaves_the_level_alone_says_neither(self, conn):
        cap = _cap(conn)
        today = START + timedelta(days=2)
        before = level(conn, today)

        op = EntryOperation(
            amount=3, unit="COUNT", occurred_on=today.isoformat(), allowance_ids=(cap,)
        )
        result = execute_operations(conn, [op], today)

        assert level(conn, today) == before
        assert not any("Level" in r.text for r in result.receipts)
