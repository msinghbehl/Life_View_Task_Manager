# LVTM-0030 — Consistency re-prices the unit; it is not a bonus

Decided 2026-09-19 in
[59 — Sustained consistency earns no more than day one](../../updates/backlog/59-design-sustained-consistency-earns-no-more-than-day-one.md).
Answers the ticket's open question — *whether* to build it, *which* shape,
the curve, and the cap — and closes the four ADR constraints it raised.

**A Streak raises the price of its own completions, inside
`core.economy_price.price`, on both sides of the `met` branch. It is not a
bonus paid on top. Because `price` already prices a realized earn and its
Forgone twin through one lookup, re-pricing the unit keeps LVTM-0013's
mirror intact by construction rather than by discipline — and needs no
exception to it.**

```
price(entity, as_of_date, met)
    = rate(as_of_date) × Weight(as_of_date) × Consistency(streak_before)
                                              ^^^^^^^^^^^^^^^^^^^^^^^^^
                         a pure function of the fold's own trajectory
                         STRICTLY BEFORE the period being priced

Consistency(s) = min( (101/100)^s , 2 )        reaches the cap at s = 70
```

## Why a bonus was refused

Ticket 59 proposed a *perfect-day bonus* and argued it satisfies
LVTM-0013's test, because you can name its forgone twin — the day you
missed one thing. That reads the test one clause too early. The test asks
whether the **earn** has a twin, not whether the *condition* is
pre-committed; a milestone also sits on a pre-committed streak and still
has no twin. [LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)
closes with the relevant instruction:

> **Milestones are the one earn with no twin, deliberately.** … Do not let
> that exception become a precedent for others.

A perfect-day bonus is precisely that precedent. Re-pricing the unit needs
no exception at all: `price` deliberately ignores `met` — both branches
compute the identical `rate × weight`, and the branch exists so that fact
is visible in a diff. Multiplying inside that one expression means a
Forgone unit is re-priced by exactly the factor its realized twin would
have been. Day 41 of a Streak costs ×1.49 to forgo *because* it pays ×1.49
to meet.

## Why the Streak, and not the complete day

59 offered two shapes and judged the perfect-day one cheaper *"because its
trigger already exists"*. Under re-pricing that inverts, for three reasons.

**The input is already in the loop.** `core.economy_habit_units` and
`core.economy_allowance_units` both already walk
`zip(periods, fold.outcomes, fold.streak_after)` and call `price` inside
it. `FoldResult.streak_after` is a per-position tuple — the number is
sitting unused beside every pricing call on both branches. The
perfect-day shape instead needs `core.heatmap.mark_for_day` per day,
which re-walks every Habit and Allowance period grid, nested inside a
fold that already walks them.

**Pause and Shield are already ruled.** `fold_period_outcomes` settles
that a `PAUSED` period holds the Streak unchanged and a `SHIELDED` one
holds it too. `mark_for_day` returns `PAUSED` and `SHIELDED` as states
*distinct from* `ALL_SATISFIED`, so a perfect-day run would need fresh
rulings on whether a frozen day and a shielded day break it — two new
decisions to buy a worse trigger.

**The perfect-day trigger is exploitable today.** `mark_for_day` excludes
a paused Period from both `required` and `satisfied`. Freeze two
Allowances, meet what remains, and the day returns `ALL_SATISFIED`. A run
of complete days would be manufacturable from the freeze command shipped
in [85](../../updates/shipped/85-freeze-a-day-from-telegram.md).

What is given up is real and should not be glossed: Consistency rewards
**depth in one commitment**, and the ask was phrased as breadth across a
complete day. The partial answer is that someone who completes the full
day every day has every commitment's Consistency climbing at once, so
sustained complete days do compound across the board. The person this does
not serve is the one at five-of-six forever, who gets no distinct signal
for the completed day. If that absence is felt, it is a separate ticket
and a separate argument — not a term smuggled into this one.

## ⚠️ It reads the Streak *coming into* the period

`streak_after[i]` is the Streak **including** period `i`, and on a `FAILED`
period it has already reset to zero. Pricing the Forgone branch with it
would hand every miss ×1.0 while its realized twin got ×1.49 — the mirror
broken silently, in the one place LVTM-0013 says it must not be.

Consistency therefore reads `streak_after[i-1]`, zero at `i = 0`. Both
branches then read the same "Streak coming into this period" number and
the symmetry is structural. It also makes the first period exactly ×1.0,
which is the correct reading of the ticket's own title.

⚠️ `is_milestone_streak` keeps reading `streak_after[i]` — the Streak
*reached* is the right input for a milestone, and the Streak *entered* is
the right input for a price. Two readings of one tuple, both correct. Do
not "fix" the inconsistency.

## The curve, the cap, and why there is a cap

[LVTM-0012](./0012-xp-is-windowed-growth-from-a-baseline.md) forbids a
lifetime total and requires every figure to carry its `since`. An uncapped
compounding factor defeats that without ever rendering a lifetime number:
`1.01^365` is **37.8×**, so a 30-day window at day 300 would dwarf the same
behaviour at day 30 and the window would become a lifetime ranking wearing
a window's clothes.

The cap is what bounds that leak. At ×2 a veteran's 30-day window can read
at most twice a beginner's for identical work — a distortion, but a stated
and bounded one, which an uncapped curve is not.

| Streak entered | Consistency |
|---|---|
| 0 (first period) | ×1.00 |
| 10 | ×1.10 |
| 25 | ×1.28 |
| 50 | ×1.64 |
| 70 | ×2.00 — cap |
| 365 | ×2.00 |

A step ladder at the existing milestone positions was rejected: it
reintroduces the ticket's own complaint (day 11 and day 24 paying the
same) one level up, and the complaint *is* flatness.

## Milestones and break losses scale, and that is correct

`milestone_bonus` and `streak_break_loss` are both shares of what a Streak
banked, so an inflated banked total scales both with no new term — the
same way they already scale with Weight, which `streak_break_loss`'s own
docstring names as the point.

| Streak | Banked flat | Banked with Consistency | Break loss flat | Break loss with |
|---|---|---|---|---|
| 70 days | 350 | 503 | 87 | **125** |
| 100 days | 500 | 803 | 125 | **200** |

Breaking a 100-day Streak costs −200 instead of −125.
[LVTM-0014](./0014-structure-punishes-the-economy-rewards.md) prices a loss
as *"the destruction of accumulated state"*, and under Consistency the
accumulated state genuinely **is** larger. Scaling it is that ADR read
correctly. Carving Consistency out of the break loss would have been the
special case, and would have required computing the banked total twice.

## Fixed constants, not a versioned table

59's point 4 left this open, reasoning that Consistency *"varies per-entity
per-day rather than globally, so it needs its own place in the model."*
That conflates the two halves. The **Streak** varies per entity per day and
is a fold, stored nowhere. The **curve** is global and constant.

`milestone_bonus`'s docstring already settles the shape for a factor in
this position — it scales an *already as-of-date-priced* sum, so *"it needs
no `effective_from` of its own."* `CONSISTENCY_RATE` and `CONSISTENCY_CAP`
sit beside `MILESTONE_SHARE` and `STREAK_BREAK_SHARE` as fixed constants.

The independent argument is this repo's own rule that **blendable is
versioned and non-blendable is refused**. A curve change landing mid-Streak
does not re-price a period, it changes what the Streak *means* halfway
through — day 40 under curve A and day 41 under curve B is two economies in
one Streak, not a blend. Retuning the curve re-prices history, exactly as
retuning `MILESTONE_SHARE` would, and is accepted on the same terms: it is
an economy redesign, not a tuning knob.

## ⚠️ A 1% step is not representable in integer XP

`price` returns `rate * weight` as an `int`, and the seeded
`habit_completion` rate is **5**. `5 × 1.01 = 5.05`, which truncates to 5 —
the first increment would not land until day 19, degrading the curve into a
step function with flats longer than the ladder this ADR just rejected.

`PricedEvent.xp` therefore carries an exact `Fraction`, and rounding
happens **once, where a figure is produced** — `growth`, `forgone`, `lost`,
`level` — never per unit. `Fraction` is exact rational, not a float, so
[LVTM-0007](./0007-amounts-are-scaled-integers.md) holds; `economy_price`
already imports it for the two shares.

Re-denominating the rates ×100 was considered and rejected. It works — a
same-`effective_from` append wins the documented tie-break and re-prices all
history uniformly with no cliff — but it buys only two digits, makes every
XP figure in the UI 100× larger, and a future 0.5%-a-day curve would need
another re-denomination. Exactness does not expire.

⚠️ The one consequence to know: `growth(A,B) + growth(B+1,C)` may differ
from `growth(A,C)` by a rounding unit. Sub-window sums are not guaranteed
to reconstruct the whole.

## Habits and Allowances only

Consistency exists exactly where a Streak exists.
`core.economy_goal_task_units` prices Goals and Tasks with no Streak
anywhere in the module, and that is not a gap to fill — a Habit is a
commitment you keep returning to, so "day 41" means something, while a
dated Task happens once and has no day 41. Goals and Tasks price at ×1.0
and that module is untouched.

## Correction and Backfill need no new machinery

59 called this *"the hardest part of it"*. Under re-pricing it dissolves.
A Correction to an old period changes the raw outcome sequence, which
changes `streak_after` at every later position, which changes every later
price — and since [LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md)
deleted the ledger, that recomputation already happens on every read. The
new numbers are not a hazard; they are the truth. If a corrected day means
the Streak was shorter, the days after it genuinely were worth less.

`core.repair_hooks.on_correction` / `on_backfill` already route to
`apply_correction_xp_high_water` / `advance_xp_high_water`, so the Level
keeps LVTM-0027's asymmetry for free: a Correction may lower it, a Backfill
never does. `Best` is unaffected — Consistency changes prices, never Streak
lengths.

## Surfaced on the receipt, nowhere else

`bot_ops.execute_writes.completion_receipt_text` already computes the
Streak and renders `✅ {name} done — streak {n}`. Consistency is a pure
function of that same number, so it appends for free and lands in the same
second as the act — [LVTM-0015](./0015-a-push-is-a-question.md)'s "rides
the write's receipt" pattern, with no new surface and no new push.

```
✅ Gym done — streak 41 · ×1.49
```

⚠️ **The displayed streak is one more than the streak that priced it.**
`current_streak` counts the completion just logged; Consistency read the
streak *entered*, which was one lower. A receipt reading `streak 41` must
therefore show `×1.49` (`1.01^40`), not `×1.50` (`1.01^41`). An implementer
computing `consistency(streak)` from the number already in the receipt
string gets the wrong factor, and the display is the one place the error
would never raise — assert this exact pairing in a test.

Rendering it beside every Streak figure in the web UI was rejected for now:
it puts a third figure on gauge rows that
[LVTM-0021](./0021-the-alert-zone-admits-what-nothing-re-announces.md)
already forbids truncating, for a number that changes by 1% a day.

## For the next engineer

- **Consistency multiplies inside `price`, on both branches.** If you ever
  find yourself adding it to only the realized side, you have reintroduced
  the hole in LVTM-0013's mirror that re-pricing exists to avoid.
- **It reads the Streak entered, not the Streak reached.** `streak_after[i-1]`,
  zero at `i = 0`. `streak_after[i]` is zero on a `FAILED` period and using
  it would break the mirror silently.
- **Never store it.** It is a pure function of the fold's trajectory, like
  everything else derived (LVTM-0006).
- **Never version the curve.** A Streak spanning two curves is not a number.
  Changing it re-prices history, knowingly, as `MILESTONE_SHARE` does.
- **Keep `Fraction` out of storage and out of per-unit rounding.** Round
  once, where a figure is produced.
- A Goal or Task pricing at ×1.0 is **not** a missing feature. It is this ADR.
