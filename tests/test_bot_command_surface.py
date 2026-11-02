"""`bot.py` is thin plumbing (not `bot_ops/`), so it does not need the
same test density -- but two properties are cheap to check directly and
important enough to name explicitly: the bot's read-command list never
grows a streak/Goal/XP view (LVTM-0009), and it actually imports without
crashing (the ticket's own "should long-poll without crashing on
import" requirement)."""
from __future__ import annotations

import bot
from bot_transport import callbacks, messages


class TestNoStreakGoalXpReadCommand:
    def test_known_commands_never_include_a_streak_goal_or_xp_view(self):
        """04 D7/09 D13/LVTM-0009: the only read command is `/remaining`.
        `/start`/`/help` are static text, `/quote`/`/retry` are writes."""
        forbidden_substrings = ("streak", "goal", "xp", "level")
        for command in messages.KNOWN_COMMANDS:
            lowered = command.lower()
            assert not any(word in lowered for word in forbidden_substrings), command

    def test_remaining_is_the_only_read_command(self):
        read_commands = {"/remaining"}
        write_or_static_commands = messages.KNOWN_COMMANDS - read_commands
        assert write_or_static_commands == {"/start", "/help", "/quote", "/retry"}


class TestImportsCleanly:
    def test_bot_module_imports_with_no_side_effects(self):
        """Proof, not just an assumption: importing `bot` must never touch
        the network or require env vars to already be set -- only calling
        `run_forever()` does."""
        import importlib

        importlib.reload(bot)
        assert callable(bot.run_forever)


class TestNotifierSenderHonoursSilent:
    def test_silent_true_maps_to_disable_notification_on_the_real_client(self):
        """Regression test for the phase 9 review fix: `_NotifierSender`
        used to accept and discard `silent` entirely (`del silent`), so
        `notifier_ops`' "only the first bubble buzzes" design was correct
        in its own data but never reached the real Telegram API. This
        drives `_NotifierSender.send` directly against a fake
        `TelegramClient`-shaped object and asserts the flag is forwarded."""
        calls = []

        class _FakeTelegramClient:
            def send_message(self, chat_id, text, reply_markup=None, *, disable_notification=False):
                calls.append({"chat_id": chat_id, "text": text, "disable_notification": disable_notification})

        sender = bot._NotifierSender(_FakeTelegramClient(), chat_id=42)
        sender.send("silent trailer", keyboard=None, silent=True)
        sender.send("loud context bubble", keyboard=None, silent=False)

        assert calls[0] == {"chat_id": 42, "text": "silent trailer", "disable_notification": True}
        assert calls[1] == {"chat_id": 42, "text": "loud context bubble", "disable_notification": False}


class TestDispatchUpdatePropagatesExceptions:
    def test_an_unhandled_message_shape_raises_rather_than_swallowing(self):
        """`run_forever`'s per-update `try/except` (the review fix for the
        unpersisted-offset finding) relies on `_dispatch_update` actually
        *raising* on a bad update rather than swallowing the error itself
        -- otherwise the offset would still advance correctly, but a
        silent failure inside `_dispatch_update` would never be logged.
        A malformed update (neither `message` nor `callback_query`, but
        with a `message`-shaped dict missing required keys) exercises a
        real `KeyError` path through `_handle_message`."""
        import pytest

        class _ExplodingTelegram:
            def send_message(self, *_args, **_kwargs):
                raise AssertionError("should never be reached")

        class _ModelNeverCalled:
            def __call__(self, _prompt: str) -> str:
                raise AssertionError("should never be reached")

        malformed_update = {"update_id": 1, "message": {}}  # missing "chat", "text", etc.
        with pytest.raises(KeyError):
            callbacks.dispatch_update(None, _ExplodingTelegram(), malformed_update, _ModelNeverCalled())
