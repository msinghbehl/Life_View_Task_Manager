# 103 — A standing rest day

Status: **shipped**
Asked for by: the user, 2026-09-26

> *"I want saturday's to be a rest day or chill day where I won't get
> penalised for not completing my tasks or habits or allowances ... I
> still want to see if I can do some of the things this day and earn
> experience from it."*

## Half of this already existed

The reward half needed **no new code**. LVTM-0024's "met wins over
paused" already decides a met period is MET even when a pause covers it.
Measured before building anything:

```
normal day, NOT done     -> failed, earned  0, forgone 10, streak break 15
normal day, done         -> met,    earned 10, forgone  0
FROZEN day, NOT done     -> paused, earned  0, forgone  0, no break
FROZEN day, done anyway  -> met,    earned 10, forgone  0, no break
```

The last line is the request, verbatim: no penalty for skipping, full XP
for doing it. What was missing was not the economics — it was a
**standing** rule.

## ⚠️ But a rest day is not a recurring freeze

`core.versions.any_pause_covers` asks whether any pause *overlaps* the
period, so a single frozen day pauses the **whole period containing it**:

```
3-per-week Habit, week Tue 09-22 .. Mon 09-28
  2 of 3 done, no freeze              -> failed,  forgone 10
  2 of 3 done, ONE Saturday frozen    -> paused,  forgone 0
  0 of 3 done, ONE Saturday frozen    -> paused,  forgone 0
```

That is defensible for a one-off — *"I was travelling Thursday"*. Applied
**every** Saturday it is ruinous: every week contains a Saturday, so
every n-per-week Habit and every weekly/monthly Allowance would be
permanently excused and could never be owed again. Gym, Walk 5,000+
steps, Go to the workplace, Cook a meal and Call family would all quietly
retire.

So the rule is:

> **A rest day excuses only a period that IS that day.** It removes that
> DAY's obligation, never that WEEK's.

A week that merely contains a rest day still owes its three gym sessions;
you do them on the other six days. That one line — `period.start ==
period.end` in `period_is_rest` — is the entire difference between this
and a freeze, and it is mutation-tested.

## What is covered

Verified against the live database for Sat 2026-10-03:

```
11 daily Habits        -> excused    (Eat a salad, Evening routine, Bath, ...)
 6 daily Allowances    -> excused    (Calories, Fruit portions, Caffeine, ...)
 6 weekly Habits       -> STILL OWED (Gym, Daily steps, Go to the workplace, ...)
```

⚠️ A daily **Cap** breached on a rest day is excused too, not just an
unmet Floor. "Nothing is penalised today" has to mean the Calories cap as
well, or the day is only half a rest day.

⚠️ Tasks are deliberately not covered, matching `day_freeze` (0022): a
dated Task's due date is versioned, so "don't count today" and "move the
deadline" are two different acts (LVTM-0025).

## Versioned, and it lands at the next boundary

The fold reads the rule, so LVTM-0024 applies exactly as it does to
`habit.state` and `allowance.active` — a mutable column would silently
re-judge every past Saturday the moment the rule changed. Rows are
appended with an `effective_from` and resolved as-of-the-date.

`PUT /rest-days` defaults `effective_from` to **tomorrow** and refuses
today or earlier, the same "a change lands at the next boundary" rule
CLAUDE.md applies to every other versioned field: flipping today's rule
at 3pm would re-judge hours already lived under the old one.

An **empty** weekday list is how the rule is turned off — it appends
"from here on, no rest days" rather than deleting history, so the
Saturdays already excused stay excused.

## Proof

```
MUTANT rest day excuses any period containing it    2 failed
MUTANT resolved as-of-now rather than as-of-date    1 failed
full suite                                       3273 passed
```

## Left open

There is no UI yet — the rule is set through `PUT /rest-days`. A toggle
row on `Today` is the obvious follow-up, along with saying *"rest day"*
rather than *"paused"* on a row excused this way, since the two are now
different reasons for the same state.
