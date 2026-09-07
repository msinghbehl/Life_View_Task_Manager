# 52 — UI: show what was completed, not only what is left

Status: shipped 2026-09-07
Reported by: the user, first day of real use

> *"I want a counter of not just remaining but also how much was
> completed too... for allowances we get how much is remaining but I also
> want how much was accomplished"*

Every figure on `Today` answered "how much is left". None answered "how
much have I done" — so the page could only ever show you the deficit,
never the day you were actually having.

## D1 — a gauge shows both numbers

Each Allowance row now carries the logged amount under the remaining one:

```
Calories   ▓▓▁▁▁▁▁▁   1,464 cal      Fluids   ▓▓▓▓▓▓▓▁    7 oz
                    1,036 cal in                        93 oz in
```

`loggedAmount = bound − remaining`, the same quantity the fill bar
already draws (ticket 47) — consumed for a Cap, contributed for a Floor.
Clamped at 0 so an over-budget Cap never reports a negative "done".

The logged figure is deliberately quieter: `remaining` is the number you
act on, `logged` is the one you are reassured by.

## D2 — ⚠️ a Cap cannot be "completed", and is not counted as one

This is the decision the ticket turns on. Three of the four kinds on the
page are **obligations you discharge**:

- a Habit is **met** when its period's quota is reached
- a Task is **Done**
- a Floor is **met** when it reaches its minimum

A **Cap is not**. You do not complete a calorie limit; you stay inside
it. Counting one as "done" at 9am because you have not eaten yet would
be the same backwards reading the fill bar had before ticket 47 — a full
score for having done nothing.

So Caps are absent from every ratio and carry their own consumed figure
on the row instead. The Allowances sub-head says **"0/4 floors met"**
rather than "0/4 met", because the ratio counts fewer things than the
list shows and an unexplained mismatch reads as a miscount. A breached
Cap is surfaced separately (`1 over`).

## D3 — a completed Task stays on the page

The Task list now queries `status: 'all'` rather than `Open`. Completing
one used to make it **vanish**, which is poor feedback — it reads as
*did that work?* — and made a `1/5 done` counter impossible, since the
finished ones are exactly what it needs to count. A done Task stays,
ticked and struck through.

⚠️ The strike-through is scoped to `.task-row`. Applied to every
`[data-done]` row it also struck through completed **Habits**, which
reads as cancelled rather than achieved — the opposite of what a done
habit means. A Habit shows completion with the ✓ and streak it already
carries.

## Result

```
TODAY                    5/18 done
  HABITS                  4/9 done
  ALLOWANCES       0/4 floors met
  TASKS                   1/5 done
THIS WEEK                 0/6 done
THIS MONTH        0/5 floors met
```
