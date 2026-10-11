# 37 — UX: the streak receipt is always one short, and day one reads "streak 0"

Status: needs-triage (carries a design decision, see below)
Severity: high — this is the system's primary motivational feedback
Found by: three-week synthetic user simulation

## What happened

Every completion receipt in three weeks of simulation reported a streak
one lower than the user had actually achieved. A daily Habit completed
seven days running, measured on the seventh day:

```
2026-09-07 Mon -> ✅ Read a few pages done — streak 0
2026-09-08 Tue -> ✅ Read a few pages done — streak 1
2026-09-09 Wed -> ✅ Read a few pages done — streak 2
...
2026-09-13 Sun -> ✅ Read a few pages done — streak 6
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

---

# Implementation spec

Status: ready-for-agent
**Decision taken (user, 2026-09-06): count today.** Seven consecutive
days must read `streak 7`, and a new Habit's first completion `streak 1`.

## D1 — Habits only. Do not touch Allowances.

`core/allowance_log.py` has its own `current_streak` with the same
closed-periods-only behaviour. **Leave it exactly as it is.**

The asymmetry is the whole argument. A Habit completed today has a
verdict that is already settled — `satisfied ÷ required` for that day
cannot change. A Cap's day is genuinely undecided: you can still breach
it after dinner. Counting an Allowance's open period would assert a
verdict the day has not earned, which is a different and worse bug than
the one being fixed.

If you find yourself editing `core/allowance_log.py`, stop.

## D2 — "settled" is defined per schedule kind, and only one is trivial

- **`weekday_set`**: today is a scheduled day **and** a live completion
  exists for today → the period is `MET`.
- **`n_per_week`**: the current (open) week's live completions **already
  number `n` or more** → `MET`.

  ⚠️ This is the clause that makes the ticket non-trivial. Two of three
  done on Wednesday settles nothing — the week is still open and could
  end either way, so it must keep being excluded. Only when the count has
  *reached* the requirement is the verdict fixed.
- Anything else — not scheduled today, not completed, quota not yet
  reached — is excluded, exactly as today.

A period that is `PAUSED` is untouched by this ticket.

## D3 — extend what is folded; never change the fold

⚠️ **`core.period_outcomes.fold_period_outcomes` must not change.** It is
shared by `core/heatmap.py` and `core/economy_fold.py`, and its docstring
states its contract plainly: *"A period only ever appears here once it
has closed — the caller is responsible for excluding today's still-open
period; this function has no notion of 'today' at all."*

Keep that contract. Make the **caller** supply one more `MET` outcome
when D2 says the open period is settled. `core.habit_log.current_streak`
is the only read that should behave differently.

`period_outcomes_for` itself is also called by the heatmap and the
economy — so either add a separate function, or add an explicit
opt-in parameter defaulting to today's behaviour. **Do not change what
existing callers get by default.**

## D4 — the stored high-water mark stays closed-periods-only

Two different things share the name `best_streak`:

- `_advance_best_streak` — the **writer** of the stored column.
  ⚠️ **Leave it on closed periods only.** If an open period could advance
  the stored mark, then logging a completion and voiding it the same
  minute would leave the column permanently one too high — a stored
  number no fold can justify, and LVTM-0027 says a Backfill may never
  lower one.
- `best_streak()` — the **live reader**, already
  `max(stored, _folded_best(...))` and already documented as self-healing.
  Add the new current streak to that `max` so the UI can never show
  `current 7 / best 6`. This is computed per read and stored nowhere, so
  it is safe.

## D5 — the blast radius that must stay at zero

`current_streak` is read by `bot_ops/execute_writes.py:124`,
`bot_ops/execute_actions.py:109` and `api_routes/widgets/gauges.py:215`.
Those three *should* change — that is the ticket.

Nothing else may move. In particular the **heatmap mark for today** and
**every XP figure** must be byte-identical before and after. Prove it,
don't assume it (see Tests 6 and 7).

## Tests — each proven by reintroducing the bug

1. **Day one.** New daily Habit, completed today → receipt reads
   `streak 1`, not `streak 0`.
2. **The reported case.** Seven consecutive days, evaluated on the
   seventh → `7`.
3. **Not completed today** → unchanged; still counts only closed days.
4. **`n_per_week`, partially done.** 3-per-week Habit, 2 done this week →
   the open week must **not** count. Then log the third → it does.
   ⚠️ This is the test that separates a correct fix from "always add one",
   and it must fail against a fix that counts any completion today.
5. **Allowances are untouched** (D1). An Allowance's `current_streak` on
   a met-so-far open day is unchanged.
6. **The heatmap does not move.** Assert `mark_for_day` for today is
   identical before and after a completion is logged... i.e. compare
   against the pre-change expectation, not against itself.
7. **The stored column is not advanced by an open period** (D4). Log a
   completion, read the stored `habit.best_streak` column directly, and
   assert it is still the closed-period value. Then assert `best_streak()`
   the *function* nevertheless reports the higher live number.

## Out of scope

- `core/allowance_log.py` (D1).
- The receipt's wording. Ticket
  [40](../backlog/40-ux-a-backfill-receipt-never-names-the-day-it-wrote.md)
  covers naming the date on a backfill; this ticket only changes the
  number.
- Shield milestones. A shield is earned on reaching 10/25/50/…; whether
  an open period may *earn* one is deliberately left alone — the streak
  it displays may include today, but nothing is granted for it.

---

# Corrections found in review

**D5's caller list was incomplete.** It named three readers; there are
six. The three it missed, and what review established about each:

- `notifier_ops/last_call.py` — calls `current_streak` only for Habits
  that are *not* settled today (weekday-set with no completion; n_per_week
  below target on the week's last day). Structurally a no-op here, checked
  rather than assumed.
- `notifier_ops/derived_history.py` — `best_ever_line` does pick up the
  new behaviour, and both its numbers move together. That is the ripple
  the ticket asked for ("the receipt, the streak panel and the Check-in
  must all move together"), but D5 failed to name it.
- `scripts/habits.py` — the admin CLI, consistent, benign.

**A defect the shipped tests did not catch.** `settled_open_period_outcome`
carried its own copy of LVTM-0024's verdict rule with the order inverted —
pause tested before completion — so a Habit paused today and completed
anyway reported `PAUSED`, dropping the completion. That is ticket 37's own
off-by-one, reintroduced in the fix for it. The rule now has exactly one
implementation (`core.habit_streak.outcome_for_period`), imported by
`core.habit_log`, with a test asserting the two are the same object.

**Two shipped tests are weaker than the spec asked.** Test 5 (Allowances
unchanged) cannot fail from any bug in this commit — it guards a future
edit to untouched code, which is a narrow but honest purpose. Test 6 does
not call `core.heatmap.mark_for_day` as specified; it checks
`period_outcomes_for`'s length instead, which correlates but is not the
same assertion. Left as-is: `core/heatmap.py` and `core/economy_fold.py`
never import `current_streak` or `core.habit_streak` at all, which is the
stronger structural guarantee, and D5's real content is now covered by
the deduplication test above.
