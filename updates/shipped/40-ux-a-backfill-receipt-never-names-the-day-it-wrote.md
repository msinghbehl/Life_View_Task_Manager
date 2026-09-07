# 40 — UX: a backfill receipt never names the day it wrote

Status: ready-for-agent
Severity: medium — the one write the user genuinely cannot verify
Found by: three-week synthetic user simulation

## What happened

On 2026-09-17:

```
"I forgot, I went to the gym on Tuesday too"
→ ✅ Gym done — streak 1
```

Identical in shape to the receipt for logging *today*. Nothing in it says
which day was written, so the user cannot tell whether the backfill
landed on Tuesday, on today, or on the wrong Tuesday.

It did work — the database shows a completion on 2026-09-15, written
after the 2026-09-16 row:

```
completed_on   created_at
2026-09-15     …T21:59:35Z     <- written last, backfilled
2026-09-16     …T21:59:34Z
```

But that took a SQL query to establish, which is not available on a
phone.

## Why it matters more than a normal receipt

A backfill is the one operation whose *target* is inferred from natural
language rather than from the clock. "Tuesday", "yesterday", "last
Friday" all require the model to resolve a date, and that resolution is
exactly what the receipt is silently omitting. Every other capture writes
to today, where the user already knows the answer.

It also interacts badly with [37](37-ux-the-streak-receipt-is-always-one-short.md):
`streak 1` after a backfill is doing real work — it means a previously
broken week is now satisfied — but with no date and an already-understated
number, that signal is unreadable.

## Fix

Name the date whenever it is not today:

```
✅ Gym done — Tue 15 Sep (backfilled) — streak 2
```

⚠️ Do not add the date unconditionally. A receipt reading `Gym done —
Sun 27 Sep` for something logged *on* the 27th is noise, and this
project's receipt language is deliberately terse.

`bot_ops/execute_writes.py:125` builds the string and already has both
`op.completed_on` and `today` in scope, so the condition is available
where the text is written.

The same applies to a backfilled Entry, which takes `occurred_on` on the
identical pattern.
