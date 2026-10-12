# 122 — The week can start on Monday

Status: **shipped**
Asked for by: the user, 2026-10-11

> *"I want to shift the allowances reset to Mon too, I want my week to be
> Mon-Sun, not Sun-Sat. We can skip today if needed as a reset day or gap
> day? What other options do we have?"*

## Why it was Sunday, and why that stops applying

LVTM-0008 fixed the Allowance week at Sunday-start because it
"reconciles against an external calendar ... so matching the phone's own
calendar is the consistent choice". The reasoning survives intact. The
premise did not: this user's week is Monday-Sunday, so Monday-start **is**
matching their calendar.

## ⚠️ The boundary is a fold input

Measured on the live database before writing anything:

```
Masturbation   Sun-start  met met FAIL FAIL
               Mon-start  FAIL met met FAIL
Dining out     Sun-start  met met FAIL FAIL
               Mon-start  met met met FAIL
```

Two of three Allowances get different **closed** verdicts, and streaks,
XP and the heatmap move with them. Changing the constant would have been
ten lines and silent retroactive erasure — exactly what LVTM-0024 rules
out. So: `week_start_version`, resolved as-of-the-date.

Confirmed on the live switch: `history preserved: True`.

## The seam cannot be clean

Sunday-weeks and Monday-weeks do not tile. Switching always leaves
either a short remnant or an over-long week; there is no third shape.
The chosen transition clips the last Sunday period to **Sun 2026-10-11
alone**, with Monday weeks from 10-12 — cheapest possible, since today
was day 1 of its week with nothing logged against any of the three.

## ⚠️ Freezing the remnant does not work, and I tried it first

The plan — the user's own suggestion, and a good one — was to freeze the
gap day. It was applied to all three Allowances and **changed nothing**:

```
Masturbation   paused_today=True   last closed verdict: met
```

LVTM-0024's **"met wins over paused"** means a Cap with nothing logged
closes MET whatever pause covers it. The remnant booked a free week and
inflated the streak regardless. The pauses were voided again.

The honest answer is that a clipped remnant yields **no verdict at
all** — those days belong to no judgeable period. Both period walks
(`core.allowance_log`, `core.economy_allowance_units`) now skip it.

⚠️ `is_clipped` is **WEEK-only**: a `month` period is legitimately 28-31
days and cannot be told from a remnant by length.

## ⚠️ Two tests that proved nothing

**A flag nobody reads is not a behaviour.**
`test_the_remnant_is_flagged_rather_than_scored` asserted only that
`clipped_remnant()` *returns* True. It never asserted a fold acted on
it, so it was green while the remnant was being scored as a free week.
The live switch found that, not the suite.

**One version never exercises the resolver.** Mutating
`resolve_as_of(versions, day)` to `versions[-1]` — i.e. resolve
as-of-NOW, which re-judges all history — left every test passing,
because with a single version the "before the first version" guard
answers every past date and the resolver is never reached. Two versions
are the minimum that tests it at all; `TestTwoChangesResolveAsOfTheDate`
exists for that, and the mutant now fails two tests.

## Also converged

All three copies of `_period_for` now delegate to one resolver.
`core.economy_allowance_units` justified its copy as "six lines of pure
calendar arithmetic with zero domain judgment in it" — true when the
week was a constant, false the moment it became versioned.

## Proof

```
MUTANT no end-clipping (regimes overlap)          3 failed
MUTANT resolve as-of-now, not as-of-the-date      2 failed  (0 before the 2-version tests)
MUTANT fold stops skipping remnants               1 failed
python                                         3889 passed
e2e chromium + mobile                           319 passed
history on the live switch                     preserved
```
