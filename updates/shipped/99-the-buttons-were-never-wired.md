# 99 — The notifier's buttons were never wired

Status: **shipped**
Asked for by: the user, 2026-09-21

> *"When I get the 9pm late call to either click done on the open tasks
> or skip, when I try to click on that telegram message, it always says
> confirmation expired."*

**Nothing had expired.** The buttons had never worked, on any tap, at any
speed.

## The cause

`bot._handle_callback_query` understood exactly one callback vocabulary:

```python
action, _, key = data.partition(":")
pending = _PENDING.pop(key, None)
if pending is None:
    telegram.answer_callback_query(callback["id"], "This confirmation has expired.")
```

`_PENDING` is the bot's own in-memory store of `confirm:<uuid>` /
`cancel:<uuid>` confirmations. The notifier emits a completely different
namespace — `checkin:<kind>:<table>:<id>:<arg>` and
`reminder_done:<item_id>` — so every notifier button fell straight
through the `_PENDING` miss and hit that message.

`question_keyboard`'s own docstring said so:

> *"a stable, parseable convention **a future inbound-callback dispatcher
> can route on** ... this phase builds the convention and the pure answer
> functions, **but not the live Telegram inbound wiring itself**"*

The dispatcher was never written. `notifier_ops.reminder.handle_done` and
`handle_snooze` had existed the whole time with **no caller**.

⚠️ **And nothing tested the convention.** `grep -rn "callback_data"
tests/` returned nothing at all, so producer and consumer were free never
to meet — which is exactly what happened.

⚠️ **The message was the most misleading one available.** It blamed
timing for wiring that could not have worked at any speed, and taught the
user their taps were too slow. The `_PENDING` miss now says *"That
confirmation is gone — the bot restarted"*, which is the truth on the one
path where it is still reachable.

## The fix

`bot._handle_callback_query` routes by namespace **before** touching
`_PENDING`, into two new transport-only helpers. The rules live in a new
pure module, `notifier_ops/answers.py`, so `bot.py` (already over the
300-line convention) grows no domain logic.

| kind | done |
|---|---|
| `reminder_done` / `reminder_snooze` | the existing `handle_done`/`handle_snooze`, finally called |
| `last_call_habit` | `done` logs the Completion; `skip` writes nothing |
| `last_call_allowance` | `done` logs exactly what is outstanding; `skip` writes nothing |
| `backfill_habit` | `yes` logs against **the period the question named**; `no` writes nothing |
| `backfill_allowance` | asks for the amount — "yes" is not a quantity |
| `review` / `overdue_goal` | says it needs a date and names the surface |

### ⚠️ `skip` is deliberately not a freeze

"⏭ Skip tonight" tapped at 9pm, once the day is visibly lost, is exactly
the save-from-slip-up act [98](./98-freeze-one-commitment.md) was
designed to refuse. Routing it to a freeze would hand back through this
button the thing that ticket declined to give — so it writes nothing and
the day closes honestly.

### ⚠️ The period now travels in the payload

`checkin:<kind>:<table>:<id>:<period_start>:<arg>`.

A Backfill names a specific past period. Without the date, "Yes" could
only guess — and re-running the candidate fold at tap time answers a
*different* question than the one on screen if anything changed in
between (logged elsewhere, day rolled over, bot restarted). The period
the user was looking at is the only correct one.

Telegram caps `callback_data` at 64 bytes and rejects the **whole send**
above it, so the push would not arrive at all rather than arrive
unclickable. `_assert_within_telegram_budget` fails loudly at build time;
the longest real payload is 54 bytes.

### ⚠️ Every failure path returns a sentence

`bot.py`'s poller wraps `_dispatch_update` in `except Exception`, so a
raise reaches the user as **complete silence** — indistinguishable from
the bug being fixed. Unknown kind, missing entity, malformed payload and
a `core` refusal all answer in words.

## Proof

```
MUTANT period_start dropped from payload   12 failed
MUTANT backfill writes today not period     1 failed
restored                                   30 passed
full suite                               3225 passed
```

Simulated against the live database:

```
Q: "Brush (evening)" closes un-met tonight unless you log it now.
     ✅ Done now      -> checkin:last_call_habit:habit:22:2026-09-21:done  parses=True
     ⏭ Skip tonight  -> checkin:last_call_habit:habit:22:2026-09-21:skip  parses=True

tapping '⏭ Skip tonight':
  👍 Left "Brush (evening)" alone — tonight closes as it stands.
```

## Left open

`backfill_allowance:yes`, `review` and `overdue_goal` answer honestly but
still need a follow-up elsewhere, because each needs a value a button
cannot carry (LVTM-0009 keeps a value-setting flow in a form, not a chat
interrogation). Worth its own ticket if the replies prove annoying in
use.
