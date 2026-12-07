"""`clients/`'s real-network wrappers, exercised with
`httpx.MockTransport` -- ⚠️ this NEVER makes a real network call, and
never references a real API key or the real openrouter.ai/api.telegram.org
DNS name as anything other than a URL string matched against a local,
in-process fake transport. This is the one place in the whole suite that
touches this module at all; `bot_ops/` itself is fully network-free."""
from __future__ import annotations

import json

import httpx
import pytest

from clients.openrouter import call_openrouter
from clients.telegram import TelegramClient, message_link


class TestCallOpenrouterFallback:
    def test_tries_the_primary_model_first(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
        seen_models = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            seen_models.append(body["model"])
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = call_openrouter("hello", client=client)

        assert result == "ok"
        assert len(seen_models) == 1

    def test_falls_back_on_primary_failure(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
        monkeypatch.setenv("OPENROUTER_MODEL", "primary/model")
        monkeypatch.setenv("OPENROUTER_FALLBACKS", "fallback/model")
        seen_models = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            seen_models.append(body["model"])
            if body["model"] == "primary/model":
                return httpx.Response(503, json={"error": "provider outage"})
            return httpx.Response(200, json={"choices": [{"message": {"content": "fallback ok"}}]})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            result = call_openrouter("hello", client=client)

        assert result == "fallback ok"
        assert seen_models == ["primary/model", "fallback/model"]

    def test_raises_when_every_model_fails(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(500, json={"error": "down"})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client, pytest.raises(httpx.HTTPStatusError):
            call_openrouter("hello", client=client)

    def test_requires_an_api_key(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
        with httpx.Client() as client, pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
            call_openrouter("hello", client=client)


class TestTelegramClient:
    def test_get_updates_passes_offset(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["params"] = dict(request.url.params)
            return httpx.Response(200, json={"result": []})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            telegram = TelegramClient("fake-token-not-real", client)
            updates = telegram.get_updates(offset=42)

        assert updates == []
        assert seen["params"]["offset"] == "42"

    def test_send_message_includes_reply_markup_when_given(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"ok": True})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            telegram = TelegramClient("fake-token-not-real", client)
            telegram.send_message(123, "hi", reply_markup={"inline_keyboard": []})

        assert seen["body"]["reply_markup"] == {"inline_keyboard": []}

    def test_send_message_defaults_to_notifying(self):
        """Phase 8's own existing call sites (receipts, confirmations)
        never pass `disable_notification` -- confirms the phase 9 review
        fix adding that parameter left their behaviour unchanged."""
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"ok": True})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            telegram = TelegramClient("fake-token-not-real", client)
            telegram.send_message(123, "hi")

        assert "disable_notification" not in seen["body"]

    def test_send_message_sets_disable_notification_when_requested(self):
        """Regression test for the phase 9 review fix: `notifier_ops`'
        paired-bubble design ("only the first bubble buzzes") is only
        real if this flag actually reaches the Bot API's own
        `disable_notification` field, not just `notifier_ops`'s own
        internal `silent` bookkeeping."""
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["body"] = json.loads(request.content)
            return httpx.Response(200, json={"ok": True})

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            telegram = TelegramClient("fake-token-not-real", client)
            telegram.send_message(123, "hi", disable_notification=True)

        assert seen["body"]["disable_notification"] is True


class TestMessageLink:
    def test_builds_an_in_app_deep_link(self):
        link = message_link(123, 456)
        assert link == "tg://openmessage?chat_id=123&message_id=456"
