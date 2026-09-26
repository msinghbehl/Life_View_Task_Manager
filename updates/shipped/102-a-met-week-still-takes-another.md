# 102 — A satisfied week still takes another

Status: **shipped**
Asked for by: the user, 2026-09-26

> *"It doesn't allow me to mark it once it's filled for this week ... the
> gym and 5000+ steps and others are done for the week, I am not able to
> add another count for them, I went to gym on fri and did 5000+ steps,
> went to office 5 times this week but I can't seem to add these after
> the counter filled since it's check marked."*

## The cause

`CommitmentsByPeriod` derived the tick from the **period**:

```tsx
const complete = !notDue && done >= required;   // the WEEK is satisfied
<HabitTick done={complete} ... />               // but the tick means TODAY
```

and `HabitTick` toggles — `done ? untick : tick`.

For a **daily** Habit "this period is satisfied" and "I did one today"
are the same sentence, which is precisely why this survived since ticket
90. For a **3-per-week** Habit sitting at 3/3 they are different
sentences, and the consequences compound:

1. the tick rendered as done on a day nothing had been logged;
2. its click therefore ran `untick`, not `tick`;
3. so a fourth gym session could not be recorded **at all**;
4. and the untick it did run targeted a day with no completion.

⚠️ **Nothing in the domain ever forbade this.** `log_completion` refuses
only a second completion on the *same day*, and
`core.economy_habit_units` already prices an n-per-week overshoot at
`min(actual, target)` — LVTM-0014's *"recorded and displayed but never
priced"*. The model has always allowed 4/3; only the UI could not say it.

## The fix

The streak panel now carries `done_today` — a separate, honest fact — and
the row splits the two concerns:

```
row state  <- complete    (the period; what 3/3 and the grey-out mean)
the tick   <- done_today  (today; what a click acts on)
```

⚠️ The counter deliberately **passes** the target rather than pinning at
it: `4/3` is the honest record of a fourth gym session, and clamping
would hide the very thing that could not be logged. `current_period_progress`
already returned an unclamped count, so this needed nothing.

## What is still refused, and stays refused

Two completions on one day. *"I went to the gym twice today"* is not what
a one-tap affordance records, and allowing it would let a single
tap-happy afternoon fabricate an entire week.

## Proof

```
MUTANT done_today derived from the period (the original bug)   2 failed
full suite                                                  3255 passed
tsc + build                                                      clean
```

Against the live database, the six Habits from the report:

```
Walk 5,000+ steps      3/3  done_today=False  -> ADD
Gym                    3/3  done_today=False  -> ADD
Cook dinner            3/5  done_today=False  -> ADD
Go to the office       3/3  done_today=False  -> ADD
Office task completed  2/2  done_today=False  -> ADD
Call Mom               2/3  done_today=False  -> ADD
```

⚠️ A note for whoever writes the next test here: weeks are **anchored to
the Habit's own `start_date`**, not to Monday
(`core.habit_streak.anchored_week_period`). The first draft of the test
file picked a mid-week `TODAY`, straddled the boundary, and quietly
logged its fixture completions into the *previous* week.
