# 37 — UX: the streak receipt is always one short, and day one reads "streak 0"

Status: needs-triage (carries a design decision, see below)
Severity: high — this is the system's primary motivational feedback
Found by: three-week synthetic user simulation

## What happened

Every completion receipt in three weeks of simulation reported a streak
one lower than the user had actually achieved. A daily Habit completed
seven days running, measured on the seventh day:

```
2026-09-07 Mon -> ✅ Read 5+ pages done — streak 0
2026-09-08 Tue -> ✅ Read 5+ pages done — streak 1
2026-09-09 Wed -> ✅ Read 5+ pages done — streak 2
...
2026-09-13 Sun -> ✅ Read 5+ pages done — streak 6
```

Seven days done. The bot says six. And **the very first completion of a
brand-new Habit reports `streak 0`** — at the exact moment the feedback
is supposed to reinforce the behaviour, it reads like the log did not
register.

## Why it happens

`bot_ops/execute_writes.py:124` prints `core.habit_log.current_streak`,
which is the raw fold over **closed** periods. Today's period has not
closed, so today is excluded — correctly, as a fold.

Confirmed the whole system agrees, so this is not a receipt-only
inconsistency:

```
7 consecutive days, evaluated on day 7:   current_streak = 6, best_streak = 6
                    the next morning:     current_streak = 7, best_streak = 7
```

## The argument that this is nevertheless wrong

For a **Cap**, excluding today is right — the day is genuinely undecided,
you can still overspend it.

For a **binary Habit already completed**, today's verdict is *already
determined and cannot change*. `satisfied ÷ required` for that day is
settled the moment the completion is written. Excluding it does not
express uncertainty; it just understates by exactly one, always.

Note `core/habit_log.py`'s own `best_streak` docstring already names
this exact situation — *"a same-day write that can't see its own period
close yet"* — and compensates for it with `max(stored, fold)`.
`current_streak` has no such compensation, and the receipt uses
`current_streak`.

## The decision this needs

⚠️ **Do not fix this by storing anything.** A streak is a fold
([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)); the fix
is presentational or in the fold's day-window, never a column.

The subtlety that makes this a decision rather than a patch: an
**n_per_week** Habit's current period is *not* settled by today's
completion — three of three done on Wednesday satisfies the week, two of
three does not, and the week is still open either way. So "count today"
cannot be applied uniformly across schedule kinds.

Candidate rule, needing an argument either way: **count the current
period when its verdict is already unambiguous** — a `weekday_set` day
that has been completed, or an `n_per_week` week whose completions have
already reached `n`. Otherwise leave it out.

Whatever is chosen, `current_streak`, the receipt, the streak panel and
the Check-in must all move together — a number that differs between chat
and the web UI is worse than one that is uniformly conservative.

## Regression test it owes

Assert the receipt text after the **first** completion of a new daily
Habit, and after seven consecutive days. Both currently report one less
than the days completed.
