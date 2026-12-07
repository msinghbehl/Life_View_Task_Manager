"""Voice notes reach the same capture path typed text does (ticket 04:
"Voice needs no new design ... the two input adapters could never
drift"). Before this existed, every voice note hit `bot.py`'s media
branch and was filed as a Motivation clip instead."""
from __future__ import annotations

import base64
from typing import Any

import pytest

from bot_ops.transcribe import TranscriptionError, transcribe


def test_audio_is_sent_as_base64_ogg_alongside_the_instruction():
    captured: list[list[dict[str, Any]]] = []

    def fake_model(messages: list[dict[str, Any]]) -> str:
        captured.append(messages)
        return "walked 20 mins at the gym"

    result = transcribe(b"fake-ogg-bytes", call_audio_model=fake_model)

    assert result == "walked 20 mins at the gym"
    content = captured[0][0]["content"]
    audio_part = next(p for p in content if p["type"] == "input_audio")
    assert audio_part["input_audio"]["format"] == "ogg"
    assert base64.b64decode(audio_part["input_audio"]["data"]) == b"fake-ogg-bytes"


def test_transcription_is_returned_verbatim_never_normalized():
    """Any cleanup here would become a second, divergent reading of a
    capture -- exactly the adapter drift ticket 04 forbids."""
    spoken = "  spent twelve dollars on lunch  "
    assert transcribe(b"x", call_audio_model=lambda _: spoken) == "spent twelve dollars on lunch"


def test_empty_audio_raises_rather_than_returning_empty_text():
    with pytest.raises(TranscriptionError):
        transcribe(b"", call_audio_model=lambda _: "unreachable")


def test_an_empty_model_reply_raises_rather_than_capturing_nothing():
    """A silent empty string would flow into the classifier and land as an
    Unclassified row the user never knowingly sent."""
    with pytest.raises(TranscriptionError):
        transcribe(b"audio", call_audio_model=lambda _: "   ")
