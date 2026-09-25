"""A Telegram outage leaves a trace (ticket 100).

> *"I came back from work and found out for some reason the internet was
> down and hence the bot didn't pick up my initial 2 voice notes but then
> I reconnected and tailscale was back online and sent another command
> but the new voice note was still not picked up."*

Two faults, one visible symptom.

**The environment fault** (not a code bug): the network dropped, macOS
negative-cached `api.telegram.org` in `mDNSResponder`, and the cache
outlived the outage. `dig` resolved the name fine because it queries a
resolver directly; `getaddrinfo` — which is what the bot uses — returned
`gaierror` **instantly**, in 0.00s, for that one host while every other
host resolved normally.

**The code fault** (this ticket): `run_forever` answered every
`httpx.HTTPError` with a bare `sleep(5); continue`. No log line, no
counter, no signal of any kind. So the bot sat unreachable for four
hours looking perfectly healthy — alive in `ps`, no errors in
`bot.error.log`, CPU ticking over — while three voice notes piled up
undelivered.

⚠️ Nothing was ultimately lost, but only by luck of protocol: Telegram
holds unconfirmed updates for 24 hours, and `bot_offset` had not
advanced past them. An hour later and they would have been gone with no
record that they ever existed.
"""
from __future__ import annotations

import pytest

from bot import _OUTAGE_LOG_AT, _POLL_RETRY_SECONDS, should_log_outage


class TestTheFirstFailureAlwaysSpeaks:
    def test_the_very_first_failure_logs(self):
        """⚠️ Load-bearing. A rule that waited for a threshold would
        leave a short outage exactly as silent as the bug being fixed —
        and a short outage that drops a voice note still dropped it."""
        assert should_log_outage(1) is True

    def test_zero_failures_is_not_an_outage(self):
        assert should_log_outage(0) is False
        assert should_log_outage(-1) is False


class TestALongOutageStaysReadable:
    @pytest.mark.parametrize("n", sorted(_OUTAGE_LOG_AT))
    def test_each_milestone_logs(self, n):
        assert should_log_outage(n) is True

    def test_it_does_not_log_every_attempt(self):
        """⚠️ The over-correction. At a 5s retry a chatty rule writes 720
        identical lines an hour and buries the one line that matters."""
        logged = [n for n in range(1, 721) if should_log_outage(n)]
        assert len(logged) < 10, f"too chatty: {logged}"

    def test_a_multi_hour_outage_keeps_ticking_hourly(self):
        """Silence after the last milestone would read as recovery."""
        assert should_log_outage(1440) is True
        assert should_log_outage(2160) is True

    def test_the_milestones_are_spread_across_the_first_hour(self):
        """Not all bunched at the start: an outage should be legible at a
        glance as "how long", not just "it happened"."""
        minutes = sorted(n * _POLL_RETRY_SECONDS / 60 for n in _OUTAGE_LOG_AT)
        assert minutes[0] < 1 and minutes[-1] >= 60


class TestTheConstantsAreSane:
    def test_retry_is_fast_enough_to_recover_promptly(self):
        """⚠️ Deliberately NOT backed off. The failing call is a DNS
        lookup, not load on Telegram, and recovery speed matters more
        than politeness for a single-user bot — the 09-24 outage ended
        the instant DNS was flushed."""
        assert 1 <= _POLL_RETRY_SECONDS <= 10
