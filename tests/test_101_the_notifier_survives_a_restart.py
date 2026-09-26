"""The notifier remembers where to push (ticket 101).

> *"My mac just drained its battery since it was unplugged all night and
> I think it shutdown, I have it back up and running but seems like the
> telegram bot is not working."*

Telegram never tells a bot which chat to push to — a chat id is only ever
learned from an **inbound** message. `bot._LAST_CHAT_ID` held it in
memory alone, so every process restart silenced the Check-in and Last
Call until the user happened to message first.

⚠️ **The pushes that exist to announce a problem were muted by exactly
the events that cause one** — a crash, a power loss, a deploy. The
original comment called this "never a data-loss concern since nothing
derived is stored", which is true and beside the point: the loss is the
*push*, not the data.

Found while checking the services after a battery drain, immediately
after a restart of my own had silently re-created the condition.
"""
from __future__ import annotations

import sqlite3

import pytest

from bot_ops.offset import get_chat_id, get_last_offset, set_chat_id, set_last_offset


class TestItSurvives:
    def test_a_stored_chat_id_reads_back(self, conn: sqlite3.Connection):
        set_chat_id(conn, 123456789)
        assert get_chat_id(conn) == 123456789

    def test_it_survives_a_new_connection(self, conn: sqlite3.Connection, db_path):
        """⚠️ The actual claim. Same file, fresh connection — which is
        what a restart is. An in-memory global passes every test that
        reuses one connection and fails only in production."""
        set_chat_id(conn, 987654321)
        conn.commit()
        fresh = sqlite3.connect(db_path)
        fresh.row_factory = sqlite3.Row
        assert get_chat_id(fresh) == 987654321
        fresh.close()

    def test_it_is_none_on_a_brand_new_database(self, conn: sqlite3.Connection):
        """NULL says "this bot has never been messaged" honestly, rather
        than a sentinel the notifier would try to push to."""
        assert get_chat_id(conn) is None

    def test_re_setting_it_overwrites(self, conn: sqlite3.Connection):
        """Called on every inbound message, which is what keeps it
        correct if the chat ever changes."""
        set_chat_id(conn, 111)
        set_chat_id(conn, 222)
        assert get_chat_id(conn) == 222


class TestItSharesTheRowWithoutDisturbingIt:
    """⚠️ Both values live on the same singleton config row, so each
    writer must leave the other alone — a botched UPDATE here would
    silently reset the long-poll offset and redeliver every update, which
    is migration 0013's whole failure mode."""

    def test_setting_the_chat_id_preserves_the_offset(self, conn: sqlite3.Connection):
        set_last_offset(conn, 31856634)
        set_chat_id(conn, 42)
        assert get_last_offset(conn) == 31856634

    def test_setting_the_offset_preserves_the_chat_id(self, conn: sqlite3.Connection):
        set_chat_id(conn, 42)
        set_last_offset(conn, 31856634)
        assert get_chat_id(conn) == 42

    def test_there_is_still_exactly_one_row(self, conn: sqlite3.Connection):
        set_chat_id(conn, 42)
        set_last_offset(conn, 7)
        assert conn.execute("SELECT COUNT(*) c FROM bot_offset").fetchone()["c"] == 1
