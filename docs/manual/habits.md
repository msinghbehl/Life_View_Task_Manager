# Habits

A Habit is a binary *"did I?"* — you did it or you didn't. Quantities
belong to an [Allowance](allowances.md) instead.

> Read [README.md](README.md) first if you have not.

```bash
python scripts/habits.py list
```

```
  id  name                      area       schedule                                         streak  best
  6   Morning walk              Fitness    3x/week (starts 2026-09-07)                      0       0
  8   Greens with lunch         Fitness    mon,tue,wed,thu,fri,sat,sun (starts 2026-09-07)  0       0
  19  Ring a friend             Personal   3x/week (starts 2026-09-07)                      0       0

  12 rows
```

`(starts …)` means the schedule is not in force yet — the Habit is **not
due**, which is different from being missed.

## Add one

```bash
python scripts/habits.py add "Stretch" --area Fitness \
    --weekdays mon,wed,fri --from 2026-09-07
```

```
  added #21  Stretch (Fitness, mon,wed,fri) starting 2026-09-07
```

Two schedule shapes, and you must pick one:

- `--weekdays mon,wed,fri` — specific days. Missing Wednesday is a miss.
- `--per-week 3` — any three days that week. *Which* days is up to you.

⚠️ **Use `--from` unless you truly mean today.** A Habit whose schedule
starts today is *due today* — adding a daily Habit on a Sunday evening
books a miss for that Sunday before you have even seen it.

There is no per-day count (*"twice a day"*). That is a Floor Allowance —
see [allowances.md](allowances.md).

## Rename and re-file

```bash
python scripts/habits.py rename 21 "Stretch 10 mins"
python scripts/habits.py refile 21 --area Personal
```

```
  #21: 'Stretch' -> 'Stretch 10 mins'
  #21 Stretch 10 mins: refiled to Personal
```

⚠️ Re-filing **moves that Habit's historical XP to the new Area.** That
is deliberate — its history genuinely belongs to where it now lives.

## Log and un-log

```bash
python scripts/habits.py done 21
python scripts/habits.py --date 2026-09-09 done 21 --on 2026-09-07
```

```
  #21: completion #1 logged for 2026-09-07 (backfilled)
```

Backfilling a closed day is expected and costs nothing — every fold in
this system runs on honest logs, so late logging is never penalised.

Logging twice is refused rather than silently duplicated:

```
  refused: habit 21 already has a live completion on 2026-09-07
```

To undo one:

```bash
python scripts/habits.py --date 2026-09-09 undo 21 --on 2026-09-07
```

```
  #21: completion on 2026-09-07 voided
```

⚠️ `--date` goes **before** the subcommand; `--on` goes after. `--date`
sets what the tool treats as *today* (which decides what counts as a
backfill), while `--on` is the day being logged.

## Change the schedule — two different acts

This is the part worth understanding, because the two look similar and
mean opposite things.

**Supersede — *"from now on, this is my schedule."*** The default.

```bash
python scripts/habits.py --date 2026-09-09 schedule 21 --weekdays mon,tue,wed,thu,fri
```

```
  #21: superseded -- new version effective 2026-09-10 (past periods unaffected)
```

```
  21|0,2,4|2026-09-07        <- untouched
  22|0,1,2,3,4|2026-09-10    <- new, lands at the next boundary
```

A new version is appended and lands **tomorrow**, never today. Every
past period keeps the verdict it was judged under.

**Correct — *"the recorded schedule was never true."*** `--correct`.

```bash
python scripts/habits.py --date 2026-09-09 schedule 21 --weekdays sat,sun --correct
```

```
  #21: corrected version 21 (effective 2026-09-07) in place -- history re-folded
```

```
  21|5,6|2026-09-07          <- edited in place, no new row
  22|0,1,2,3,4|2026-09-10    <- unaffected
```

History re-folds against the corrected schedule, and `best_streak` may
**fall** — which is right, because the old peak was computed from a
schedule that was wrong.

⚠️ Nothing infers which you meant from the size of the change. Only you
know whether the past was *different* or merely *superseded*
([LVTM-0025](../adr/0025-a-correction-differs-a-backfill-completes.md)).

## What cannot be changed

Switching between fixed weekdays and N-per-week is **refused**:

```bash
python scripts/habits.py schedule 21 --per-week 3
```

```
  refused: supersede_schedule on a weekday_set Habit accepts only `weekdays`
  -- switching to n_per_week is refused; archive and create a new Habit instead
```

The two count different periods, so a streak spanning both is not a
number ([LVTM-0024](../adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).
Retire it and add a new one. **This is a decision, not a missing flag.**

## Retire one

```bash
python scripts/habits.py rm 21
```

```
  retired #21 Stretch 10 mins (soft-deleted -- the row is still there)
```

Prompts first; `-y` skips the prompt. Soft-delete, so the row survives
and a raw `SELECT` still shows it, while `list` and every fold exclude
it. Its past completions stay recorded.
