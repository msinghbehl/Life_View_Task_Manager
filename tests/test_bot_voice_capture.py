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

from bot_transport import messages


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
    monkeypatch.setattr(messages, "transcribe", lambda audio, **_: "walked 20 mins at the gym")
    captured: list[str] = []
    monkeypatch.setattr(
        messages,
        "handle_inbound_text",
        lambda conn, text, today, model, from_voice=False, transcript=None, food_model=None: captured.append(text) or _no_op_outcome(),
    )

    telegram = _FakeTelegram()
    messages.handle_message(conn, telegram, _voice_message(), model=lambda _: "{}")

    # The spoken words reached the same extractor typed text does...
    assert captured == ["walked 20 mins at the gym"]
    assert telegram.downloaded == ["voice-file-abc"]
    # ...and nothing was filed away as motivation.
    assert conn.execute("SELECT COUNT(*) AS n FROM motivation").fetchone()["n"] == 0
    assert not any("Motivation library" in m for m in telegram.sent)


def test_a_photo_still_seeds_the_motivation_library(conn: sqlite3.Connection, monkeypatch):
    """The media path is how 07 D4 seeds the library -- routing voice away
    from it must not take photos with it."""
    monkeypatch.setattr(messages, "handle_inbound_text", lambda *a, **k: _no_op_outcome())

    telegram = _FakeTelegram()
    messages.handle_message(conn, telegram, _photo_message(), model=lambda _: "{}")

    assert conn.execute("SELECT COUNT(*) AS n FROM motivation").fetchone()["n"] == 1
    assert any("Motivation library" in m for m in telegram.sent)


def test_a_failed_transcription_says_so_and_records_nothing(
    conn: sqlite3.Connection, monkeypatch
):
    """⚠️ It must NOT fall back to saving the note as a clip. That silent
    substitution -- capture becomes something else, receipt reports
    success -- is precisely what the original bug looked like."""
    def _boom(_audio: bytes, **_: object) -> str:
        raise messages.TranscriptionError("model returned an empty transcription")

    monkeypatch.setattr(messages, "transcribe", _boom)
    monkeypatch.setattr(messages, "handle_inbound_text", lambda *a, **k: _no_op_outcome())

    telegram = _FakeTelegram()
    messages.handle_message(conn, telegram, _voice_message(), model=lambda _: "{}")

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


def test_voice_message_forwards_from_voice_true_and_transcript_to_handle_inbound_text(
    conn: sqlite3.Connection, monkeypatch
):
    """Finding 1: The voice→from_voice wiring in bot.py has zero test
    coverage. This test verifies that _handle_message actually forwards
    from_voice=True and the verbatim transcript to handle_inbound_text.

    This test discriminates: it will fail if from_voice=False is hardcoded
    in the voice branch (the exact regression the validator tested for)."""
    # Capture the kwargs passed to handle_inbound_text
    captured_kwargs: list[dict[str, Any]] = []

    def _spy_handle_inbound_text(conn, text, today, model, from_voice=False, transcript=None, food_model=None):
        captured_kwargs.append({
            "text": text,
            "from_voice": from_voice,
            "transcript": transcript,
        })
        return _no_op_outcome()

    monkeypatch.setattr(messages, "handle_inbound_text", _spy_handle_inbound_text)
    monkeypatch.setattr(messages, "transcribe", lambda audio, **_: "walked twenty minutes at the gym")

    telegram = _FakeTelegram()
    messages.handle_message(conn, telegram, _voice_message(), model=lambda _: "{}")

    # Verify that handle_inbound_text was called with from_voice=True
    assert len(captured_kwargs) == 1
    assert captured_kwargs[0]["from_voice"] is True
    assert captured_kwargs[0]["transcript"] == "walked twenty minutes at the gym"
    assert captured_kwargs[0]["text"] == "walked twenty minutes at the gym"


def test_typed_message_forwards_from_voice_false_to_handle_inbound_text(
    conn: sqlite3.Connection, monkeypatch
):
    """Verify that typed messages forward from_voice=False (the default)
    to handle_inbound_text -- proves the flag is correctly scoped to voice
    only and does not leak to typed messages."""
    captured_kwargs: list[dict[str, Any]] = []

    def _spy_handle_inbound_text(conn, text, today, model, from_voice=False, transcript=None, food_model=None):
        captured_kwargs.append({
            "text": text,
            "from_voice": from_voice,
            "transcript": transcript,
        })
        return _no_op_outcome()

    monkeypatch.setattr(messages, "handle_inbound_text", _spy_handle_inbound_text)

    telegram = _FakeTelegram()
    typed_message = {
        "chat": {"id": 1},
        "message_id": 12,
        "text": "walked twenty minutes",
    }
    messages.handle_message(conn, telegram, typed_message, model=lambda _: "{}")

    # Verify that handle_inbound_text was called with from_voice=False
    assert len(captured_kwargs) == 1
    assert captured_kwargs[0]["from_voice"] is False
    assert captured_kwargs[0]["transcript"] is None
    assert captured_kwargs[0]["text"] == "walked twenty minutes"
