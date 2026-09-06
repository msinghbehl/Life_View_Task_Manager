# 35 — Bug: the heatmap and the XP economy count soft-deleted commitments forever

Status: ready-for-agent
Severity: **critical** — live in the current database, worsens daily
Found by: three-week synthetic user simulation (2026-09-07 → 2026-09-27)

## The problem

`core/heatmap.py` and `core/economy_fold.py` enumerate commitments with
`SELECT id FROM habit` / `FROM allowance` / `FROM goal` — the **base
tables**, not the `_live` views. A soft-deleted Habit therefore keeps
being folded as *due and unmet* on every day for the rest of time.

This violates the project's own stated convention:

> **Never hard-delete.** Soft-delete via `deleted_at`; read through the
> `_live` views ([LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md)).

## Proof

Against a copy of the live database, in which five setup/test Habits were
soft-deleted on 2026-09-06 — asking for a day **six months later**:

```
2027-03-01   as shipped (SELECT id FROM habit):  11 verdicts, 11 failed
2027-03-01   reading habit_live instead:          9 verdicts,  9 failed
```

The two extra failures are Habits that no longer exist. They never stop.

Mutation check: swapping `_all_habit_ids` to read `habit_live` changes
the count; swapping it back restores it. The difference is entirely the
deleted rows.

## Why this matters more than it looks

1. **A fully-met day becomes unreachable.** `mark(day) = satisfied ÷
   required` can never reach 1.0 again once any daily Habit has been
   deleted, so the heatmap is permanently capped at `partial` and the
   `--good` "empty-and-complete win"
   ([LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md))
   can never be drawn. Verified: `mark_for_day` returns `PARTIAL` for
   2027-03-01 on a database with no activity at all.
2. **Forgone XP accrues from ghosts, forever.** `core/economy_fold.py`
   has the identical enumeration at lines 53, 57 and 63, so every deleted
   Habit, Allowance and dated Goal keeps pricing a counterfactual daily.
   The Growth view's Forgone figure grows on its own.
3. **It is already true of the live database.** Five Habits and one Goal
   are soft-deleted there right now; three of the Habits were daily. This
   is not hypothetical damage waiting on a future deletion.

## Scope

- `core/heatmap.py:65` — `_all_habit_ids`
- `core/heatmap.py:69` — `_all_allowance_ids`
- `core/economy_fold.py:53, 57, 63` — habit, allowance, dated-goal ids

## The decision this needs

Filtering on `deleted_at IS NULL` alone is **not** obviously right, and
this ticket must not be implemented as a blind find-and-replace.

A Habit deleted on 2026-09-20 was genuinely due on 2026-09-19. Erasing
its whole history would rewrite closed verdicts — the thing
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
exists to prevent. The likely correct rule is **date-bounded**: a
commitment is due on day `d` iff `deleted_at IS NULL OR deleted_at > d`,
which keeps history honest and stops the bleeding at the deletion date.

Note this makes deletion behave like `allowance.archived_from` already
does in `api_routes/widgets/gauges.py:118`. That symmetry is probably the
model to copy, and may be the better fix: a deletion **is** an archival
with the boundary set to the deletion day.

## Regression test it owes

⚠️ Per CLAUDE.md, prove the test by reintroducing the bug. A test that
only asserts a count on today's data will pass against the broken code —
the failure only appears **after** the deletion date. The test must:

1. create a daily Habit, complete it, assert the day marks `all_met`
2. soft-delete it
3. assert a **later** day's mark is unaffected by the deleted Habit
4. assert an **earlier**, pre-deletion day still counts it
