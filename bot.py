"""The Telegram bot entrypoint (phase 8, ticket 29): real long-polling
and message dispatch. Mirrors `api.py`'s role for `bot_ops/` --
everything importable and testable with no network at all lives in
`bot_ops/`; the two real network clients live in `clients/`;
turning one update into `bot_ops` calls lives in `bot_transport/`. This
file is the process: environment, real clients, the poll loop and the
notifier tick.

⚠️ **No authentication code exists anywhere in this file** (LVTM-0005) --
a Telegram bot token is itself the only credential in play, and this
process never opens a public port; long-polling only ever makes outbound
requests to `api.telegram.org`.

The bot writes through `core/` directly (via `bot_ops/`) and **never**
calls `api.py` over HTTP -- every rule has exactly one implementation
(this project's own `CLAUDE.md`).

Run with `python bot.py`. Required environment variables are documented
in `.env.example` at the repo root.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from datetime import datetime
from typing import Any

import httpx

from bot_ops.change_set_approval import send_requested_approvals
from bot_ops.offset import get_chat_id, get_last_offset, set_last_offset
from bot_transport import state
from bot_transport.callbacks import dispatch_update
from core.db import connect, run_migrations
from core.model_caller import ModelCaller
from notifier_ops.messages import Keyboard, as_transport_payload
from notifier_ops.nightly import run_nightly_checks
from clients.openrouter import make_food_model_caller, make_model_caller
from clients.telegram import TelegramClient

_logger = logging.getLogger(__name__)

# How often `run_forever`'s loop re-checks the notifier's own windows
# (`notifier_ops.schedule`) -- "roughly once a minute" (ticket 30),
# not tied to Telegram's own long-poll cadence.
_NOTIFIER_CHECK_INTERVAL_SECONDS = 60

#: Seconds between `getUpdates` retries while Telegram is unreachable.
#: Deliberately short and NOT backed off -- recovery speed matters more
#: than politeness for a single-user bot, and the failing call is a DNS
#: lookup, not load on Telegram.
_POLL_RETRY_SECONDS = 5

#: Consecutive-failure counts that get a log line, so a long outage
#: leaves a readable trail instead of one line every five seconds.
#: Roughly: immediately, 30s, 1min, 5min, 15min, 1h, then hourly.
_OUTAGE_LOG_AT = frozenset({1, 6, 12, 60, 180, 720})


def should_log_outage(consecutive_failures: int) -> bool:
    """Whether this failure count deserves a log line.

    ⚠️ Pulled out of `run_forever` purely so it can be tested --
    `run_forever` is an unbounded real-network loop and carries
    `pragma: no cover`, so anything left inline is untestable by
    construction. The 2026-09-24 outage was invisible for four hours
    precisely because the only code that knew about it lived there.

    ⚠️ The FIRST failure always logs. A rule that waited for a threshold
    would leave a short outage as silent as the bug being fixed, and a
    short outage that drops a voice note is still a dropped voice note."""
    if consecutive_failures <= 0:
        return False
    return consecutive_failures in _OUTAGE_LOG_AT or consecutive_failures % 720 == 0

DB_PATH_ENV_VAR = "LVTM_DB_PATH"
DEFAULT_DB_PATH = "lifeview.db"
TELEGRAM_TOKEN_ENV_VAR = "TELEGRAM_BOT_TOKEN"

def _get_db_path() -> str:
    return os.environ.get(DB_PATH_ENV_VAR, DEFAULT_DB_PATH)


class _NotifierSender:
    """Adapts `notifier_ops.nightly.Sender` to the real `TelegramClient`
    (phase 9 addition). `silent` maps directly onto
    `TelegramClient.send_message`'s `disable_notification` parameter (a
    review-fix addition to that method) -- so "only the first bubble
    buzzes" (`CheckinPush`/`LastCallPush`'s own `disable_notification`
    fields, already correct at the data layer) now actually reaches the
    real Telegram API too, not just this module's own tests."""

    def __init__(self, telegram: TelegramClient, chat_id: int):
        self._telegram = telegram
        self._chat_id = chat_id

    def send(self, text: str, *, keyboard: Keyboard | None, silent: bool) -> None:
        if not text:
            return
        reply_markup = as_transport_payload(keyboard) if keyboard is not None else None
        self._telegram.send_message(
            self._chat_id, text, reply_markup=reply_markup, disable_notification=silent
        )


def _maybe_run_notifier(
    conn: Any, telegram: TelegramClient, model: ModelCaller, last_check: float
) -> float:
    """Phase 9 addition: a thin, throttled tick inside the existing poll
    loop -- no second process, no background thread (CLAUDE.md: "keep
    dependencies minimal"). Runs at most every
    `_NOTIFIER_CHECK_INTERVAL_SECONDS`; every actual scheduling decision
    (which window, which dedupe) lives in `notifier_ops.schedule`/
    `notifier_ops.nightly`, fully unit-tested there with a fixed clock --
    this function only supplies the real one."""
    now_monotonic = time.monotonic()
    if now_monotonic - last_check < _NOTIFIER_CHECK_INTERVAL_SECONDS:
        return last_check
    if state.last_chat_id is not None:
        try:
            run_nightly_checks(
                conn, datetime.now(), _NotifierSender(telegram, state.last_chat_id), model
            )
        except Exception:  # noqa: BLE001 -- one bad tick must never crash the poller
            _logger.exception("error running nightly notifier checks")
    return now_monotonic


def _send_change_set_approvals(conn: Any, telegram: TelegramClient) -> None:
    """Ticket 167: drain the review screen's "Approve in Telegram" requests on
    every loop iteration, outside the notifier's throttle -- one indexed
    query, and the person is waiting on the reply."""
    chat_id = state.last_chat_id
    if chat_id is None:
        return
    try:
        send_requested_approvals(
            conn, lambda text, markup: telegram.send_message(chat_id, text, reply_markup=markup)
        )
    except Exception:  # noqa: BLE001 -- one bad drain must never crash the poller
        _logger.exception("error sending Change set approval requests")


def run_forever() -> None:  # pragma: no cover -- real network loop, see module docstring
    token = os.environ.get(TELEGRAM_TOKEN_ENV_VAR)
    if not token:
        raise RuntimeError(f"required environment variable {TELEGRAM_TOKEN_ENV_VAR} is not set")

    conn = connect(_get_db_path())
    run_migrations(conn)

    with httpx.Client() as http_client:
        telegram = TelegramClient(token, http_client)
        model = make_model_caller(http_client)
        # ⚠️ Separate caller, not the same one reused: `notifier_ops.coaching`
        # asks for free prose, never JSON, so it must not carry the
        # classifier's `response_format: json_object` -- OpenAI-family
        # fallback models 400 outright on that combination (see
        # `clients.openrouter.call_openrouter`'s own docstring).
        prose_model = make_model_caller(http_client, json_mode=False)
        # The nutrition lookup's own caller: `OPENROUTER_FOOD_MODEL` if set,
        # else the classifier's. Built here, not inside `bot_ops` (ticket 126).
        food_model = make_food_model_caller(http_client, fallback=model)
        # ⚠️ Review fix: previously a plain local variable defaulting to
        # `None` on every process start. `getUpdates(offset)` is the only
        # thing that tells Telegram's servers "stop redelivering
        # everything up to here" -- if the process crashes (or is
        # restarted by systemd/a VPS reboot) between finishing an update
        # and making that next call, every update since the last
        # successful one is redelivered from scratch. New-row operations
        # write unconditionally with no confirmation step, so a
        # redelivered "gym done, $12 on lunch" silently doubled a
        # Completion and an Entry. Persisting to `bot_offset`
        # (migration 0013) after every update this process finishes
        # handling closes that window.
        offset = get_last_offset(conn)
        # ⚠️ Ticket 101. Restores the notifier's destination from the
        # database, so a restart no longer silences the Check-in and Last
        # Call until the user happens to message first. Telegram never
        # tells a bot where to push -- a chat id is only ever learned
        # from an inbound message -- so holding it in memory alone meant
        # the pushes that exist to announce a problem were muted by
        # exactly the events that cause one (a crash, a power loss, a
        # deploy).
        if state.last_chat_id is None:
            state.last_chat_id = get_chat_id(conn)
        # ⚠️ Phase 9 addition: the notifier's own throttled tick -- see
        # `_maybe_run_notifier`'s docstring. `getUpdates`'s own long-poll
        # `timeout` already makes this loop iterate roughly every 30s even
        # with no inbound traffic, so no extra sleep/thread is needed to
        # give the notifier a regular heartbeat.
        last_notifier_check = 0.0

        # ⚠️ Ticket 100. `get_updates` failing used to `sleep(5); continue`
        # in complete silence -- no log line, no counter, nothing. A
        # four-hour outage (2026-09-24: the network dropped, macOS
        # negative-cached `api.telegram.org`, and the cache outlived the
        # outage) was therefore indistinguishable from a quiet afternoon.
        # The bot looked alive in `ps`, wrote no errors, and dropped three
        # voice notes on the floor -- recoverable only because Telegram
        # holds unconfirmed updates for 24h.
        #
        # An outage must leave a trace. `consecutive_failures` is a plain
        # local, not a stored number: it describes THIS process's current
        # connectivity, not domain history, so LVTM-0006 has nothing to
        # say about it.
        consecutive_failures = 0

        while True:
            try:
                updates = telegram.get_updates(offset)
            except httpx.HTTPError as exc:
                consecutive_failures += 1
                # Log the first failure, then back off logarithmically so
                # a long outage leaves a readable trail rather than 720
                # identical lines an hour.
                if should_log_outage(consecutive_failures):
                    _logger.warning(
                        "bot.py: cannot reach Telegram (%s attempt%s, ~%d min): %s: %s",
                        consecutive_failures,
                        "" if consecutive_failures == 1 else "s",
                        consecutive_failures * _POLL_RETRY_SECONDS // 60,
                        type(exc).__name__,
                        exc,
                    )
                time.sleep(_POLL_RETRY_SECONDS)
                continue
            if consecutive_failures:
                _logger.warning(
                    "bot.py: Telegram reachable again after %s failed attempt%s (~%d min)",
                    consecutive_failures,
                    "" if consecutive_failures == 1 else "s",
                    consecutive_failures * _POLL_RETRY_SECONDS // 60,
                )
                consecutive_failures = 0

            for update in updates:
                try:
                    dispatch_update(conn, telegram, update, model, food_model)
                except Exception:  # noqa: BLE001 -- isolate one bad update, never crash the poller
                    _logger.exception("error handling update %s", update["update_id"])
                # Offset advances (and is persisted) regardless of
                # whether handling succeeded or raised -- a permanently
                # malformed update must not be redelivered forever, and
                # the goal here is "never redeliver something already
                # processed," not "retry a broken update indefinitely."
                offset = update["update_id"] + 1
                set_last_offset(conn, offset)

            _send_change_set_approvals(conn, telegram)
            last_notifier_check = _maybe_run_notifier(conn, telegram, prose_model, last_notifier_check)


if __name__ == "__main__":  # pragma: no cover
    # Configured here, not at import time: `basicConfig` mutates the
    # *root* logger, so doing it at module scope silently forced every
    # importer (both bot test modules, any future script) to ERROR-only
    # global logging as an import side effect. Only the entrypoint gets
    # to decide a process-wide logging policy.
    #
    # stderr specifically, because launchd captures this process's stderr
    # into `bot.error.log` (`logs/`, or `~/LifeView/logs` once deployed) --
    # the file read when the bot misbehaves. Routing these anywhere else
    # loses them.
    logging.basicConfig(
        level=logging.ERROR,
        format="bot.py: %(message)s",
        stream=sys.stderr,
    )
    try:
        run_forever()
    except RuntimeError as exc:
        _logger.error(str(exc))
        sys.exit(1)
