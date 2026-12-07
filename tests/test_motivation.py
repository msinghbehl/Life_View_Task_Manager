"""The Motivation library's capture path (07 D4, widened by 18 D4;
phase 8, ticket 29). Every test is shaped (rows inserted) -> read/write
result -- adding is capture, the bot's own write path; curating (retire,
edit) is web-only but the core function is exercised here directly."""
from __future__ import annotations

import sqlite3

import pytest

from core.motivation import (
    add_clip,
    add_quote,
    get_motivation_or_raise,
    last_shown_on,
    list_live_motivation,
    record_shown,
    retire_motivation,
    times_shown,
)


def _area_id(conn: sqlite3.Connection, label: str = "Fitness") -> int:
    return conn.execute("SELECT id FROM area WHERE label = ?", (label,)).fetchone()["id"]


class TestAddQuote:
    def test_adds_a_quote(self, conn: sqlite3.Connection):
        motivation_id = add_quote(
            conn, "Discipline is choosing between what you want now and what you want most."
        )
        row = get_motivation_or_raise(conn, motivation_id)
        assert row["kind"] == "quote"
        assert row["body"] == "Discipline is choosing between what you want now and what you want most."
        assert row["file_id"] is None
        assert row["clip_type"] is None
        assert row["retired_at"] is None

    def test_adds_a_quote_with_area_tag_and_link(self, conn: sqlite3.Connection):
        area_id = _area_id(conn)
        motivation_id = add_quote(
            conn, "Keep going.", area_id=area_id, telegram_message_link="tg://openmessage?chat_id=1&message_id=2"
        )
        row = get_motivation_or_raise(conn, motivation_id)
        assert row["area_id"] == area_id
        assert row["telegram_message_link"] == "tg://openmessage?chat_id=1&message_id=2"

    def test_rejects_empty_body(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            add_quote(conn, "   ")


class TestAddClip:
    def test_adds_a_video_clip(self, conn: sqlite3.Connection):
        motivation_id = add_clip(conn, "video", "BAADBAADrwADBREAAWJ", caption="race day")
        row = get_motivation_or_raise(conn, motivation_id)
        assert row["kind"] == "clip"
        assert row["clip_type"] == "video"
        assert row["file_id"] == "BAADBAADrwADBREAAWJ"
        assert row["caption"] == "race day"
        assert row["body"] is None

    def test_adds_a_voice_clip(self, conn: sqlite3.Connection):
        motivation_id = add_clip(conn, "voice", "AwADBAADbXX")
        row = get_motivation_or_raise(conn, motivation_id)
        assert row["clip_type"] == "voice"

    def test_adds_a_photo_clip(self, conn: sqlite3.Connection):
        motivation_id = add_clip(conn, "photo", "AgADAgADq6cxG24")
        row = get_motivation_or_raise(conn, motivation_id)
        assert row["clip_type"] == "photo"

    def test_rejects_empty_file_id(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            add_clip(conn, "video", "  ")

    def test_rejects_unknown_clip_type(self, conn: sqlite3.Connection):
        with pytest.raises(ValueError):
            add_clip(conn, "gif", "abc123")  # type: ignore[arg-type]


class TestRetireMotivation:
    def test_retires_a_quote(self, conn: sqlite3.Connection):
        motivation_id = add_quote(conn, "Keep going.")
        retire_motivation(conn, motivation_id)
        row = get_motivation_or_raise(conn, motivation_id)
        assert row["retired_at"] is not None

    def test_rejects_double_retire(self, conn: sqlite3.Connection):
        motivation_id = add_quote(conn, "Keep going.")
        retire_motivation(conn, motivation_id)
        with pytest.raises(ValueError):
            retire_motivation(conn, motivation_id)


class TestListLiveMotivation:
    def test_excludes_retired_rows(self, conn: sqlite3.Connection):
        live_id = add_quote(conn, "Live one.")
        retired_id = add_quote(conn, "Retired one.")
        retire_motivation(conn, retired_id)

        live = [row["id"] for row in list_live_motivation(conn)]
        assert live_id in live
        assert retired_id not in live


class TestShownFold:
    def test_never_shown_folds_to_zero_and_none(self, conn: sqlite3.Connection):
        motivation_id = add_quote(conn, "Fresh.")
        assert times_shown(conn, motivation_id) == 0
        assert last_shown_on(conn, motivation_id) is None

    def test_record_shown_advances_the_fold(self, conn: sqlite3.Connection):
        motivation_id = add_quote(conn, "Fresh.")
        record_shown(conn, motivation_id, slot="checkin", shown_at="2026-08-01T08:00:00.000Z")
        record_shown(conn, motivation_id, slot="checkin", shown_at="2026-08-05T08:00:00.000Z")

        assert times_shown(conn, motivation_id) == 2
        assert last_shown_on(conn, motivation_id) == "2026-08-05T08:00:00.000Z"

    def test_shown_is_never_a_stored_flag_on_motivation_itself(self, conn: sqlite3.Connection):
        """LVTM-0006: `motivation` itself carries no `seen`/`shown` column
        at all -- the fold lives entirely in `motivation_shown`."""
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(motivation)").fetchall()
        }
        assert not any("seen" in c or "shown" in c for c in columns)
