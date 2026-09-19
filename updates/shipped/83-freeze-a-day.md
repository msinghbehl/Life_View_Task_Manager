# 83 — Freeze a day

Status: **shipped**
Asked for by: the user, 2026-09-18

> *"Do we have the functionality to freeze the day, where all the habits,
> allowances etc are frozen or paused for a day — anything we do log gets
> added and we do get the XP, but essentially it's frozen so there's no
> need to have it."*

## ⚠️ Half of it already existed, and that half was the hard half

Before writing anything, the four combinations were measured directly:

```
normal day, missed              earned 0    forgone 10
normal day, completed           earned 10   forgone 0
PAUSED, missed                  earned 0    forgone 0    ← nothing owed
PAUSED, completed  ← the ask    earned 10   forgone 0    ← still earns
```

That last row is the whole "and we do get the XP" clause, and it needed
**no economic change at all**:
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)'s
*"met wins over paused"* already decides a met period is `MET` even when a
pause covers it. **A pause removes the obligation, never the reward.**

What did not exist was a way to say it for a *day*. `habit_pause` and
`allowance_pause` are per-entity and bot-only, so a full freeze meant
**30 separate commands** (17 habits + 13 allowances), each needing the
right id, and 30 voids to undo.

## The integration is one function, deliberately

A frozen day **is** a one-day pause covering everything. So
`frozen_day_intervals` returns `(day, day)` tuples in the exact shape the
pause machinery already speaks, and the two places that load pauses —
`core.habit_streak.live_pauses` and `core.allowance_log._live_pauses` —
append them.

⚠️ Every downstream fold then inherits the behaviour **unchanged**: the
streak fold, the economy fold, the six heatmap Mark states.
`core.versions.any_pause_covers` — the single interval-overlap test both
entity kinds already share — was not touched, and nothing new had to learn
what a freeze is. The codebase had already done the work of having one
copy of that rule; this just used it.

## ⚠️ One row, not thirty

Written as 30 pause rows a freeze would take 30 voids to undo and would
**silently fail to cover any Habit created afterwards** — with nothing to
report it. Stored once as a property of the day, it covers whatever exists
when the fold runs. Pinned by a test that creates a Habit *after* freezing
and asserts it is still covered.

⚠️ **Storing it does not breach LVTM-0006.** "I took Thursday off" is a
declared fact — an *input* to the folds, like a completion or a pause —
never an output of one. Nothing derived from it is stored; the Marks,
streaks and XP all still fold fresh on every read.

## Scope, as the user set it

**Tasks are not covered.** A dated Task's due date is versioned, so "don't
count today" and "move the deadline" are two different acts and LVTM-0025
forbids inferring one from the other. A Task due on a frozen day is still
due.

**Only today or later.** Freezing a closed day would erase a Forgone
figure the user may have already read, repaint a Mark, and possibly
restore a broken streak — a **Correction**, which is a separate act.
Refused with the reason in the message, and written up as
[84](../backlog/84-design-freezing-a-day-that-has-already-closed.md).

⚠️ **Un-freezing a past day is refused too, and that symmetry is
load-bearing.** Without it, a day could be frozen today and un-frozen next
week — re-introducing the retroactive verdict change through the back
door. Its own test says so.

## The surfaces

`GET`/`POST`/`DELETE /days/{day}/freeze`, plus a control on `Today`:
`Freeze today` when it is not, and a banner when it is —

> **Today is frozen.** Nothing is due and nothing is forgone — anything
> you log still counts and still earns.

⚠️ **The banner exists because a frozen day looks almost identical to a
normal one.** The gauges still read, the habits still list, logging still
moves the numbers. The only difference is that nothing is *owed*, and that
is invisible until the day closes and no Forgone appears. An unstated
state is indistinguishable from a broken one — the same lesson as ticket
80's cached `Today`.

⚠️ `GET` carries **`can_change`** so no client re-derives the past-day
rule. A UI deciding that for itself would be a second copy of a rule
`core` owns, and the two would drift.

⚠️ The control **vanishes** rather than greying out on a day that cannot
change: freezing a closed day is a *different act*, not a disabled version
of this one.

⚠️ Neither `--bad` nor the alert zone. A rest day is a chosen, healthy
act — LVTM-0028 reserves `--bad` for breaches, and
[LVTM-0021](../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md)
admits only a persistent decaying condition nothing will re-announce.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Habit loader ignores freezes | 2 failures |
| Allowance loader ignores freezes | 2 failures |
| Freeze interval left open-ended (every later day frozen) | the unfrozen-day-still-charges test |
| Allow freezing the past | 2 failures |
| Banner never renders when frozen | 2 failures |
| Control shown on a day that cannot change | 1 failure |

The open-ended mutation matters most: a freeze that leaked into every
following day would silence the whole economy, which is far worse than the
missing feature.

- 3027 Python tests pass (25 new), ruff clean, `tsc --noEmit` clean.
- 346 e2e passed, 0 failed, across Chromium/Firefox/WebKit (4 new).
- Two `Today` snapshots re-baselined — diff reviewed, and it is exactly
  the new control plus the shift it causes.

⚠️ **A process note on my own testing.** Two banner mutations first
appeared to pass. They had not — my `grep … | tail -1` was printing only
the trailing `N passed` line and swallowing the `N failed` line above it.
The mutations were caught all along; the filter was hiding it. Worth
recording, because a mutation test that silently reports success is
strictly worse than not running one.

## Still bot-less

There is no Telegram command for this yet — `freeze` is not an
`ActionVerb`, and adding one means a classifier operation that takes a
**date instead of an entity id**, which every existing action shape
assumes. Deliberately left out rather than bolted on. For now it is the
web control or `POST /days/{day}/freeze`.
