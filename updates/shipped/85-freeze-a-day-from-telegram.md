# 85 — Freeze a day from Telegram

Status: **shipped**
Asked for by: the user, 2026-09-18

> *"Can you have the Telegram bot have that functionality of when I say
> freeze today, it freezes the whole day."*

[83](./83-freeze-a-day.md) built the engine and a web control but shipped
no bot command, and said why: `freeze` is not an `ActionVerb`, and every
action shape assumes an entity id.

## A new operation, not a seventh verb

`FreezeOperation` is the **only** operation that names a **date** instead
of an entity id. Bending `ActionOperation.ref` into carrying a date would
make the id convention mean two things — and that convention is already
load-bearing (`done 7`, `pause H16`, `void E19`).

⚠️ `freeze=False` is the undo, so "unfreeze today" needs no second
operation type: one shape, one confirmation path, and the prompt says
which direction it is going.

⚠️ The parser validates the date and refuses a non-boolean `freeze` at
the boundary. **`"false"` is truthy in Python**, and that single field is
the entire difference between freezing a day and un-freezing it — a
silent inversion of the act.

## Proposed, never written inline

`pause` on **one** entity already waits for a confirming tap (04 D10).
This pauses every Habit and Allowance for a day, so it cannot reasonably
skip the gate.

The blast radius argues the same way: a mis-heard voice note would remove
every obligation for a day, and the failure is quiet — the page still
renders, the gauges still read, and the only symptom is that nothing is
owed, invisible until the day closes and no Forgone appears.

The prompt names the date, the direction and the consequence in full — a
✅ reading only "Freeze?" would be the rubber stamp LVTM-0029 objects to:

```
🧊 Freeze Today (2026-09-18)?
Every Habit and Allowance stops being due for that day — no misses,
no forgone XP, no broken streaks.
⚠️ Tasks are NOT affected; anything due that day stays due.
Anything you log anyway still counts and still earns.
```

⚠️ The Tasks line is there because it is the one thing a user would
reasonably assume and be wrong about. Its own test asserts it.

## ⚠️ Refusals are spoken, never raised

`bot.py`'s poller wraps `_dispatch_update` in `except Exception`, so a
raise reaches the user as **complete silence** — and silence after "freeze
today" is indistinguishable from success, for an act whose whole effect is
invisible. So every refusal comes back as a `Question`, and a new
`_dispatch_pending` keeps it out of `pending`: queued as a proposal it
would offer a ✅ that could only fail.

```
freeze yesterday   ❓ 2026-09-17 has already closed, so it can't be frozen —
                      that would rewrite a day you've already been scored on.
freeze today       ✅ 🧊 2026-09-18 is frozen. Nothing is due — log whatever
                      you like, it still counts.
freeze today       ❓ 2026-09-18 is already frozen.
unfreeze today     ✅ 🔥 2026-09-18 is no longer frozen.
unfreeze tomorrow  ❓ 2026-09-19 isn't frozen, so there's nothing to undo.
```

⚠️ `core.day_freeze` re-checks the rules at confirm time rather than
trusting the proposal — a proposal built yesterday and tapped today has
had the world move underneath it. Its own test freezes the day by another
route between the proposal and the tap.

## ⚠️ A found problem: the classifier was deciding legality

`freeze yesterday` first classified to **zero operations** — the model
judged for itself that a past day was not allowed and emitted nothing.

`bot.py` does not go silent on that (it holds the text and replies *"Got
it — nothing logged for that"*, ticket 41's guard), so nothing was lost.
But a specific request got a generic non-answer, and the user would have
no idea *why*.

The prompt now says to emit the operation for whatever day was named,
**including a past one**, and let the system answer. That is the division
this codebase already keeps everywhere else: the classifier classifies,
`core` decides what is allowed, and the refusal carries the real reason.

Verified: `freeze yesterday` → `2026-09-17`, `freeze last tuesday` →
`2026-09-15`, both answered with the explicit refusal above.

⚠️ `pause H16` still classifies as a per-entity `Action`, and `2 eggs`
still as `Food` — the new operation did not swallow its neighbours.

## Verified — mutation-proven

| Mutation | Caught by |
|---|---|
| Write the freeze inline instead of proposing it | 4 failures |
| Queue a refusal as something tappable | 1 failure |
| Accept a stringy `freeze` flag | 1 failure |
| Drop the Tasks warning from the prompt | 1 failure |

- 3042 Python tests pass (15 new), ruff clean.
- End-to-end through the real classifier and dispatch on a **copy** of the
  live database; the live `day_freeze` table still holds **0 rows**.
- Bot restarted.

## Note

⚠️ **Nothing of the user's was frozen.** 83's work and this ticket's were
exercised only against test databases and a `VACUUM INTO` copy — confirmed
by `SELECT count(*) FROM day_freeze` on the live file, which is 0. The
user's *"oh no, I don't want everything frozen today"* was about exactly
this, and it was already true.
