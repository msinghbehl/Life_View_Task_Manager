# Tasks

A one-off thing to do. A **loop** is the same shape but recurring.

> Read [README.md](README.md) first if you have not.

```bash
python scripts/tasks.py list
python scripts/tasks.py list --area Financial --status open
```

```
  id  body                                      area       status  due
  1   Buy running shoes                         Fitness    Open    2026-09-07
  2   Move savings into a higher-rate account   Financial  Open    2026-09-07
  3   File the refund form and post it          Financial  Open    2026-09-07

  5 rows
```

## Add one

```bash
python scripts/tasks.py add "Book dentist" --area Personal --due 2026-09-20
```

```
  added #6  Book dentist (Personal, due 2026-09-20)
```

Leave `--due` off for something with no deadline. ⚠️ A **dateless Task
earns no XP and marks no heatmap day** when completed — not an oversight:
only pre-commitment earns
([LVTM-0013](../adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)).
Committing to *when* is what makes finishing it worth something.

`--kind loop` for a recurring one. Omit `--area` and it lands in
`Unsorted` for triage at `/inbox`.

## Edit

```bash
python scripts/tasks.py edit 6 --body "Book dentist for a cleaning"
python scripts/tasks.py edit 6 --area Personal
```

## Change the due date — two different acts

A Task's due date is **versioned**, which surprises people. It has to be:
the closed-period fold reads it to decide whether a day was *due at all*,
so a plain mutable column would let re-dating an overdue Task silently
erase its own Forgone XP and flip a past heatmap mark.

**Supersede — *"it's due later now."*** The default.

```bash
python scripts/tasks.py --date 2026-09-09 due 6 --to 2026-09-25
```

```
  #6: superseded -- due 2026-09-25 from the next day boundary onward
```

```
  6|2026-09-20|2026-09-06     <- untouched
  7|2026-09-25|2026-09-10     <- new, next boundary
```

**Correct — *"I typed the wrong date."*** `--correct`.

```bash
python scripts/tasks.py --date 2026-09-09 due 6 --to 2026-09-30 --correct
```

```
  #6: corrected version 6 (effective 2026-09-06) to 2026-09-30 in place -- history re-folded
```

```
  6|2026-09-30|2026-09-06     <- edited in place, no new row
  7|2026-09-25|2026-09-10     <- unaffected
```

⚠️ `--to` is the new due date; `--date` (before the subcommand) is what
counts as *today*. They are different, and mixing them up once landed a
boundary a week off — which is why they no longer share a name.

## Complete one

```bash
python scripts/tasks.py --date 2026-09-09 done 6
```

```
  #6: Book dentist -- Done (2026-09-09)
```

A completion is an **event record**, not a setting — which is why there
is no `edit --status`.

## Delete one

```bash
python scripts/tasks.py rm 6
```

```
  deleted #6 (soft-deleted -- the row is still there)
```

Prompts first; `-y` skips it. **Prefer `done` over `rm`** for anything
you actually finished — `rm` says it should never have existed, and
throws away the XP you earned.
