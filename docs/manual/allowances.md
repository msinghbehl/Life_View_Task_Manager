# Allowances

An Allowance is a *quantity per period* — "at most 2500 calories a day",
"at least $500 saved a month". If the thing is a yes/no, it is a
[Habit](habits.md) instead.

> Read [README.md](README.md) first if you have not.

```bash
python scripts/allowances.py list
```

```
  id  name             area       direction  period  unit          bound             status
  1   Calories         Fitness    cap        day     CALORIES      2500 CALORIES     starts 2026-09-07
  3   Water           Fitness    floor      day     FLUID_OUNCES  100 FLUID_OUNCES  starts 2026-09-07
  6   Monthly saving          Financial  floor      month   USD           500.00 USD        starts 2026-09-07
```

- **cap** — a ceiling. Going over is a **Breach**.
- **floor** — a minimum. Falling short settles at the end of the period.

`starts …` means it is not in force yet. It cannot receive an Entry until
that date, and that is not an error — it is simply not due.

## Add one

```bash
python scripts/allowances.py add "Caffeine budget" --area Financial \
    --cap --period week --unit USD --amount 25.00 --from 2026-09-07
```

```
  added #14  Caffeine budget (Financial, cap per week) 25.00 USD from 2026-09-07
```

You type `25.00`; it is stored as `2500` — an integer count of cents.
**Amounts are never floats** ([LVTM-0007](../adr/0007-amounts-are-scaled-integers.md)),
because a float cent silently drifts once you start folding thousands of
Entries. Same for every unit: `--amount 2500` for CALORIES, `--amount 3`
for COUNT.

⚠️ `--from` matters. An Allowance starting today opens a period you never
intended to be judged — that is exactly what gave the Calories cap a
three-day streak it had not earned.

## Rename, re-file, archive

```bash
python scripts/allowances.py rename 14 "Caffeine spend"
python scripts/allowances.py refile 14 --area Personal
python scripts/allowances.py archive 14 --from 2026-09-30
```

```
  #14: 'Caffeine budget' -> 'Caffeine spend'
  #14 Caffeine spend: archived from 2026-09-30 (stays due before that date)
```

**Archive is not delete.** It stops being due *from that date onward* and
stays due before it, so history keeps its verdicts. That is what you want
when a commitment ends — not `rm`, which removes it from view entirely.

## Change the bound — two different acts

**Supersede — *"my new limit is X."*** The default.

```bash
python scripts/allowances.py --date 2026-09-09 bound 14 --amount 30.00
```

```
  #14: superseded -- 30.00 USD effective 2026-09-10 (past periods unaffected)
```

```
  16|2500|2026-09-07     <- untouched
  17|3000|2026-09-10     <- new, next boundary
```

⚠️ It lands **tomorrow, never today**. Tightening a Cap at 3pm must not
fire a Breach for what you already spent under the old bound.

**Correct — *"the recorded limit was wrong."*** `--correct`.

```bash
python scripts/allowances.py --date 2026-09-09 bound 14 --amount 20.00 --correct
```

```
  #14: corrected version 16 (effective 2026-09-07) to 20.00 USD in place -- history re-folded
```

```
  16|2000|2026-09-07     <- edited in place, no new row
  17|3000|2026-09-10     <- unaffected
```

History re-folds, and `best_streak` may **fall** — correct, since the old
peak was measured against a bound that never existed.

⚠️ Never inferred from the size of the change; you say which you mean
([LVTM-0025](../adr/0025-a-correction-differs-a-backfill-completes.md)).

## What cannot be changed, ever

**`direction`** (cap ↔ floor), **`period`** (day ↔ week ↔ month) and
**`unit`**. There is no flag for any of them:

```bash
python scripts/allowances.py bound 14 --amount 5 --direction floor
```

```
  allowances.py: error: unrecognized arguments: --direction floor
```

These define what a *period is*. A streak spanning a cap→floor switch, or
a day→week switch, is not a number
([LVTM-0024](../adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).

Archive the old one and add a new one. Both remain in the record, which
is honest: you had one commitment, then a different one.

## Retire one

```bash
python scripts/allowances.py rm 14
```

```
  retired #14 Caffeine spend (soft-deleted -- the row is still there)
```

Prompts first; `-y` skips it. Soft-delete, so the row and its Entries
survive.

**`archive` vs `rm`:** archive when the commitment genuinely ended and
the history should still count. `rm` when it should not have been there
at all.

## Logging against one

That is [entries.md](entries.md) — or just tell the bot.
