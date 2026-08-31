"""`bot_ops.offset` -- the persisted Telegram long-poll offset (phase 8
review fix, migration 0013_bot_offset.sql).

Regression coverage for the finding this closes: without persistence,
`bot.py::run_forever` reset to `offset=None` on every process restart,
so Telegram redelivered every update since the last successful
`getUpdates` call -- and new-row operations write unconditionally, so a
redelivered message silently duplicated a Completion/Entry/Item.
"""
from __future__ import annotations

import sqlite3

from bot_ops.offset import get_last_offset, set_last_offset


def test_starts_at_none_on_a_freshly_migrated_database(conn: sqlite3.Connection) -> None:
    assert get_last_offset(conn) is None


def test_set_then_get_round_trips(conn: sqlite3.Connection) -> None:
    set_last_offset(conn, 42)
    assert get_last_offset(conn) == 42


def test_a_later_set_overwrites_the_earlier_one(conn: sqlite3.Connection) -> None:
    set_last_offset(conn, 1)
    set_last_offset(conn, 2)
    assert get_last_offset(conn) == 2


def test_the_offset_survives_a_reopened_connection_to_the_same_file(
    conn: sqlite3.Connection, db_path
) -> None:
    """The exact scenario the fix targets: a process restart. A brand
    new connection to the same on-disk file (simulating `bot.py`
    restarting and calling `connect()` again) must see the persisted
    value, not `None`."""
    set_last_offset(conn, 7)
    conn.commit()

    reopened = sqlite3.connect(db_path)
    reopened.row_factory = sqlite3.Row
    try:
        assert get_last_offset(reopened) == 7
    finally:
        reopened.close()
