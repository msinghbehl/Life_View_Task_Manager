# 100 — A Telegram outage leaves a trace

Status: **shipped**
Asked for by: the user, 2026-09-24

> *"I came back from work and found out for some reason the internet was
> down and hence the bot didn't pick up my initial 2 voice notes but then
> I reconnected and tailscale was back online and sent another command
> but the new voice note was still not picked up."*

Two faults, one symptom. Only the second is a code bug — but the second
is what turned a brief outage into a four-hour blackout.

## The environment fault

The network dropped; macOS **negative-cached** `api.telegram.org` in
`mDNSResponder`; the cache outlived the outage. So reconnecting, and
Tailscale coming back, changed nothing.

The signature is unusually clean:

```
dig api.telegram.org              -> 149.154.166.110   (queries a resolver directly)
getaddrinfo("api.telegram.org")   -> gaierror in 0.00s (what the bot uses)
getaddrinfo("openrouter.ai")      -> ok
getaddrinfo("google.com")         -> ok
```

One host, failing **instantly** with no network round trip, while both
configured resolvers answer it fine. That is a cached negative, not a
connectivity problem — and `nameserver[0]` being Tailscale's MagicDNS
(`100.100.100.100`) is why "Tailscale is back" felt like it should have
fixed it.

Fixed with `sudo dscacheutil -flushcache && sudo killall -HUP mDNSResponder`.

## The code fault

```python
try:
    updates = telegram.get_updates(offset)
except httpx.HTTPError:
    time.sleep(5)
    continue
```

No log line. No counter. No signal of any kind.

So the bot sat unreachable for four hours **looking perfectly healthy**:
alive in `ps`, CPU ticking over, nothing in `bot.error.log` since
2026-09-13. Every diagnostic said fine. Meanwhile three voice notes piled
up undelivered, and the only way to tell was to notice that
`source='bot'` writes had stopped at 13:16 while `source='web'` writes
continued to 17:15.

⚠️ **Nothing was ultimately lost, but only by luck of protocol.**
Telegram holds unconfirmed updates for 24 hours and `bot_offset`
(31856601) had not advanced past them, so all three were still queued and
processed the moment DNS recovered:

```
31856601   09-24 15:53   voice 2s
31856602   09-24 16:17   voice 2s
31856603   09-24 17:15   voice 1s
```

An hour later they would have been gone with no record they ever existed.

## The fix

The loop now counts consecutive failures and logs them, escalating so a
long outage leaves a readable trail rather than 720 identical lines an
hour — and logs again on recovery, with how long it was out.

⚠️ **The first failure always logs.** A rule that waited for a threshold
would leave a short outage exactly as silent as the bug being fixed, and
a short outage that drops a voice note still dropped it.

⚠️ `should_log_outage` is a module-level pure function rather than an
inline condition, purely so it can be tested: `run_forever` is an
unbounded real-network loop carrying `pragma: no cover`, so anything left
inline there is untestable by construction. **That is precisely why this
bug survived** — the only code that knew about the outage lived in the
one function no test can reach.

⚠️ The retry stays at 5s and is deliberately **not** backed off. The
failing call is a DNS lookup, not load on Telegram, and recovery speed
matters more than politeness for a single-user bot.

## Proof

```
MUTANT log only after 60 failures    5 failed
restored                            12 passed
full suite                        3237 passed
```

## Still open

An outage is now visible in `logs/bot.error.log`, which is better than
invisible but still requires looking. The honest next step is for the bot
to *say* it was out — a "⚠️ I was unreachable 15:53–17:20, here are the
messages I only just received" line on recovery, which needs the recovery
path to know which updates were backlogged. Worth its own ticket.
