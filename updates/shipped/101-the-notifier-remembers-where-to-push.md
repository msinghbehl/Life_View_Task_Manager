# 101 — The notifier remembers where to push

Status: **shipped**
Asked for by: the user, 2026-09-26

> *"My mac just drained its battery since it was unplugged all night and
> I think it shutdown, I have it back up and running but seems like the
> telegram bot is not working, can you check and ensure everything is
> working fine."*

## What the check actually found

Nothing was broken by the power event. Worth recording, because the
evidence contradicted the premise at almost every point:

```
uptime            up 5 days 19:05      -> the Mac SLEPT, it never rebooted
bot / api pids    unchanged since 09-21 -> neither process ever died
integrity_check   ok                    -> WAL survived intact
foreign_key_check clean
backups           daily through 09-26 03:00
DNS               api.telegram.org ok   -> not a repeat of ticket 100
pending queue     0, offset 31856634    -> nothing stranded
```

The 4.1 MB WAL against a 495 KB database looked alarming and is not:
4,140,632 / 4096 = **1010 pages**, sitting right on SQLite's default
1000-page auto-checkpoint threshold. Steady state, not a leak.

The bot's socket died when the machine slept and the retry loop had
already recovered by the time anyone looked.

## The real bug, found while looking

`bot._LAST_CHAT_ID` was an **in-memory global**. Telegram never tells a
bot which chat to push to — a chat id is only ever learned from an
inbound message — so on every process restart the notifier had nowhere
to send and went silent until the user happened to message first.

⚠️ **The pushes that exist to announce a problem were muted by exactly
the events that cause one**: a crash, a power loss, a deploy. Check-in
and Last Call are the surfaces that would otherwise have said "I was
gone"; they are the surfaces a restart disables.

The original comment called it *"never a data-loss concern since nothing
derived is stored"*. True, and beside the point — the loss is the
**push**, not the data.

⚠️ It was also self-inflicting during this very investigation: restarting
the services to get ticket 100's outage logging live silently re-created
the condition, which is how it surfaced.

## The fix

Migration `0026` adds `chat_id` to `bot_offset`, loaded once at startup
and written on every inbound message.

⚠️ A column on `bot_offset` rather than a new table, deliberately: both
values answer the same question — *what must this bot remember about its
Telegram connection across a restart?* — and CLAUDE.md's AUTOINCREMENT
exception already covers that exact singleton config table.

⚠️ The two writers share one row, so each must leave the other alone. A
botched `UPDATE` that reset `last_offset` would redeliver every update
and silently double-write every Completion and Entry in it — migration
0013's entire failure mode. Pinned by three tests.

## Proof

```
MUTANT set_chat_id clobbers last_offset   1 failed
MUTANT chat id kept in memory only        4 failed
full suite                             3244 passed
```

## ⚠️ One-time action required

`chat_id` is `NULL` on the live database — it has never been captured,
and Telegram's queue tail was empty so it could not be back-filled. **The
next inbound message to the bot seeds it permanently.** Until then the
notifier still has nowhere to push, exactly as before.
