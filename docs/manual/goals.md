# Goals

A Goal is an outcome you either reach or don't — *"clear the car loan by
June"*. Something that recurs forever is an
[Allowance](allowances.md); something you either did or didn't today is a
[Habit](habits.md).

> Read [README.md](README.md) first if you have not.

```bash
python scripts/goals.py list
```

```
  id  name                  area       kind        target            status  progress
  2   Run a half marathon   Fitness    open_ended  review every 30d  active  -
  3   Reach goal weight     Fitness    dated       2026-12-07        active  180.0/165.0 POUNDS (0%)
  4   Clear the car loan    Financial  dated       2028-06-01        active  8000.00/0.00 USD (0%)
```

- **dated** — has a deadline, and slipping it costs something.
- **open-ended** — no deadline, reviewed on a cadence instead.
- **measured** — carries a number that folds from a Reading log.

## Add one

```bash
python scripts/goals.py add "Read 12 books" --area Personal --open-ended

python scripts/goals.py add "Lose weight" --area Fitness --dated \
    --target-date 2026-12-31 \
    --unit POUNDS --measure level --start 180.0 --target 165.0
```

The four measure fields are **all-or-nothing and fixed at creation**. You
can retune `--start`/`--target` later, but you cannot add a measure to a
Goal created without one.

`--measure level` is a *current value* (weight, salary). `--measure sum`
accumulates (money saved). Progress is
`(current − start) / (target − start)` either way, so a descending Goal
needs no special flag.

## Record progress

```bash
python scripts/goals.py --date 2026-09-09 reading 3 --value 178.5
```

```
  #3: reading #1 logged for 2026-09-09 (178.5 POUNDS)
```

A Reading is a *measurement*, not an Entry — it belongs to one Goal, has
no unit of its own, and earns no XP. To undo one:

```bash
python scripts/goals.py void-reading 1
```

```
  reading #1: voided
```

Voided, not deleted — the current value re-folds without it.

## Extend a deadline — this one costs you

```bash
python scripts/goals.py extend 3 --to 2026-12-15 --reason "travel week"
```

```
  #3: extended to 2026-12-15 -- extension 3/3 used (this was the last one)
```

⚠️ **Extending is a punishment, and the reason is mandatory.** You get
**three extensions per Goal, ever**. The fourth is refused:

```
  refused: goal 3 has already been extended 3 times -- only Achieved or Missed remain
```

That is the entire punishment for slipping — an overdue Goal costs **no
XP** ([LVTM-0014](../adr/0014-structure-punishes-the-economy-rewards.md)).
Structure punishes; the economy only rewards.

Which is why there is no `--target-date` on `edit`:

```bash
python scripts/goals.py edit 3 --target-date 2027-01-01
```

```
  goals.py: error: unrecognized arguments: --target-date 2027-01-01
```

A plain field edit would be a free, unlimited extension — it would delete
the whole punishment. The refusal is the feature.

The count is not a stored column, incidentally: it folds from the
`goal_extension` rows, like everything else derived
([LVTM-0006](../adr/0006-nothing-derived-is-stored.md)).

## Edit what can be edited

```bash
python scripts/goals.py edit 3 --name "Goal weight by December"
python scripts/goals.py edit 3 --target 170.0
python scripts/goals.py edit 3 --area Personal
```

Name, Area, `--start`, `--target`, `--cadence`. Re-filing an Area moves
that Goal's historical XP with it.

## Settle one

```bash
python scripts/goals.py achieve 2
python scripts/goals.py miss 2
```

```
  #2: marked Achieved
```

⚠️ A measured Goal **never auto-closes** on hitting its target — reaching
165 lbs does not mark it Achieved. Closing a Goal is a decision you make,
because "I hit the number once" and "I am done" are different claims.

## Retire one

```bash
python scripts/goals.py rm 9
```

```
  deleted #9 Sample goal (soft-deleted -- the row is still there)
```

Prompts first; `-y` skips it.

**`rm` vs `miss`:** `miss` records that you did not make it — real
history, honestly kept. `rm` says the Goal should not have been there.
Reach for `miss` far more often.
