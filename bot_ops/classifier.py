"""Message -> Operation list, via a model call this module never makes
itself (04 D1/D9; LVTM-0003; CONTEXT.md "Operation").

⚠️ **Never calls the real OpenRouter API.** `call_model` is injected by
the caller (`bot.py`'s real long-poll loop passes a function that hits
OpenRouter over HTTP; every test here passes a plain Python callable that
never touches a network). That single seam is what makes this module's
retry/failure logic fully testable with zero network calls, and what
lets a cost-guard test assert "exactly one call" against a counting mock.

Prompt construction (`bot_ops.classifier_prompt`) and response parsing
(`bot_ops.classifier_parse`) are split into their own files purely to
keep each under this project's ~300-line convention -- both are
re-exported here so `bot_ops.classifier` stays the one public import
site for "the classifier" as a whole.

One model call per message on the happy path; up to two attempts total
when the model is unreachable or returns something that fails to parse
as valid Operations -- after two failures `classify_message` returns
`None`, and the caller (`bot_ops.dispatch`) holds the message as
`Unclassified` (CONTEXT.md: "the model was unreachable or returned
garbage twice").
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from bot_ops.classifier_parse import parse_response
from bot_ops.classifier_prompt import ClassifierContext, build_prompt, load_context
from bot_ops.operations import Operation

__all__ = [
    "ClassificationResult",
    "ClassifierContext",
    "ModelCaller",
    "build_prompt",
    "classify_message",
    "load_context",
]

MAX_ATTEMPTS = 2

# `call_model(prompt) -> raw response text`. A plain callable (not a
# Protocol class) is enough: tests pass a counting lambda/object, and
# `bot.py`'s real caller is a thin function wrapping an OpenRouter HTTP
# POST -- there is no state either side needs beyond "text in, text out".
ModelCaller = Callable[[str], str]


@dataclass(frozen=True)
class ClassificationResult:
    operations: list[Operation]
    raw_response: str


def classify_message(
    conn: sqlite3.Connection,
    message: str,
    today: date,
    call_model: ModelCaller,
    max_attempts: int = MAX_ATTEMPTS,
) -> ClassificationResult | None:
    """One message in, up to `max_attempts` model calls out. Returns
    `None` once every attempt has failed -- the caller then holds the
    message as `Unclassified` rather than dropping it."""
    context = load_context(conn)
    prompt = build_prompt(context, message, today)

    for _attempt in range(max_attempts):
        try:
            raw = call_model(prompt)
        except Exception:  # noqa: BLE001, S112 -- any model-call failure (network, timeout,
            # provider outage) is a retry candidate, not a bug to log here; the
            # final failure reason surfaces on the held Unclassified row instead.
            continue
        try:
            operations = parse_response(context, raw)
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
        return ClassificationResult(operations=operations, raw_response=raw)

    return None
