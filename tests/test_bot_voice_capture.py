"""A voice note is CAPTURE, not media.

The reported bug: saying "I walked in the gym for 20 minutes today" into
the bot answered "✨ Saved to the Motivation library." Ticket 04 settled
that voice feeds the same capture path as typed text ("`transcribe.py`
feeds the same capture path, so spoken amounts reach the same extractor
as typed ones", and the port table lists it "Port as-is"), but the
transcription step was never ported, so `bot.py`'s media branch -- which
ran ahead of everything else -- swallowed every voice note and answered
with a receipt claiming success.
"""
from __future__ import annotations

import sqlite3
from typing import Any

import bot


class _FakeTelegram:
    """Records what the bot said and what it tried to download."""

    def __init__(self, audio: bytes = b"ogg-bytes"):
        self.sent: list[str] = []
        self.downloaded: list[str] = []
        self._audio = audio

    def send_message(self, chat_id: int, text: str, reply_markup: Any = None, **_: Any) -> None:
        self.sent.append(text)

    def download_file(self, file_id: str) -> bytes:
        self.downloaded.append(file_id)
        return self._audio


def _voice_message() -> dict[str, Any]:
    return {
        "chat": {"id": 1},
        "message_id": 10,
        "voice": {"file_id": "voice-file-abc"},
    }


def _photo_message() -> dict[str, Any]:
    return {
        "chat": {"id": 1},
        "message_id": 11,
        "photo": [{"file_id": "photo-file-xyz"}],
    }


def test_a_voice_note_is_transcribed_and_captured_never_saved_as_a_clip(
    conn: sqlite3.Connection, monkeypatch
):
    monkeypatch.setattr(bot, "transcribe", lambda audio: "walked 20 mins at the gym")
    captured: list[str] = []
    monkeypatch.setattr(
        bot,
        "handle_inbound_text",
        lambda conn, text, today, model: captured.append(text) or _no_op_outcome(),
    )

    telegram = _FakeTelegram()
    bot._handle_message(conn, telegram, _voice_message(), model=lambda _: "{}")

    # The spoken words reached the same extractor typed text does...
    assert captured == ["walked 20 mins at the gym"]
    assert telegram.downloaded == ["voice-file-abc"]
    # ...and nothing was filed away as motivation.
    assert conn.execute("SELECT COUNT(*) AS n FROM motivation").fetchone()["n"] == 0
    assert not any("Motivation library" in m for m in telegram.sent)


def test_a_photo_still_seeds_the_motivation_library(conn: sqlite3.Connection, monkeypatch):
    """The media path is how 07 D4 seeds the library -- routing voice away
    from it must not take photos with it."""
    monkeypatch.setattr(bot, "handle_inbound_text", lambda *a, **k: _no_op_outcome())

    telegram = _FakeTelegram()
    bot._handle_message(conn, telegram, _photo_message(), model=lambda _: "{}")

    assert conn.execute("SELECT COUNT(*) AS n FROM motivation").fetchone()["n"] == 1
    assert any("Motivation library" in m for m in telegram.sent)


def test_a_failed_transcription_says_so_and_records_nothing(
    conn: sqlite3.Connection, monkeypatch
):
    """⚠️ It must NOT fall back to saving the note as a clip. That silent
    substitution -- capture becomes something else, receipt reports
    success -- is precisely what the original bug looked like."""
    def _boom(_audio: bytes) -> str:
        raise bot.TranscriptionError("model returned an empty transcription")

    monkeypatch.setattr(bot, "transcribe", _boom)
    monkeypatch.setattr(bot, "handle_inbound_text", lambda *a, **k: _no_op_outcome())

    telegram = _FakeTelegram()
    bot._handle_message(conn, telegram, _voice_message(), model=lambda _: "{}")

    assert conn.execute("SELECT COUNT(*) AS n FROM motivation").fetchone()["n"] == 0
    assert any("couldn't make out that voice note" in m for m in telegram.sent)
    assert not any("Motivation library" in m for m in telegram.sent)


class _NoOpOutcome:
    unclassified_id = None
    result = None


def _no_op_outcome() -> Any:
    outcome = _NoOpOutcome()
    outcome.result = type("R", (), {"receipts": [], "questions": [], "pending": []})()
    return outcome
