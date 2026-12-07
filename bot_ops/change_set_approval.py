"""Sends the web screen's "Approve in Telegram" requests (ticket 167 D4;
LVTM-0042).

The bot's poll loop calls `send_requested_approvals` on every iteration.
Each message is the Receipt to the person's own press on the review
screen, carrying stateless `cs:approve:<id>` / `cs:discard:<id>` buttons
that `bot_transport.callbacks` answers from the database alone.
"""
from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from typing import Any

from core.change_sets.lines import HISTORY_KINDS
from core.change_sets.requests import lines_phrase, mark_sent, unsent_requests
from core.change_sets.store import get_change_set

_logger = logging.getLogger(__name__)

Sender = Callable[[str, dict[str, Any]], None]


def approval_keyboard(request_id: int) -> dict[str, Any]:
    return {
        "inline_keyboard": [[
            {"text": "✅ Approve", "callback_data": f"cs:approve:{request_id}"},
            {"text": "✗ Discard", "callback_data": f"cs:discard:{request_id}"},
        ]]
    }


def send_requested_approvals(conn: sqlite3.Connection, send: Sender) -> None:
    """Send every unsent request, then mark it sent. A failed send stays
    unsent for the next loop and is logged, never raised into the poller."""
    for request in unsent_requests(conn):
        change_set = get_change_set(conn, request.change_set_id)
        selected = [line for line in change_set.lines if line.selected]
        history = sum(1 for line in selected if line.kind in HISTORY_KINDS)
        rewrites = f" ({history} rewrite history)" if history else ""
        text = (f"{change_set.summary}\n{lines_phrase(len(selected))} selected{rewrites}. "
                "✅ approves exactly what the screen showed.")
        try:
            send(text, approval_keyboard(request.id))
        except Exception:  # noqa: BLE001 -- retried next loop, never crashes the poller
            _logger.exception("could not send Change set approval request %s", request.id)
            continue
        mark_sent(conn, request.id)
