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

---

# Implementation spec

Status: ready-for-agent

## D1 — the rule: a deletion is an archival, dated

A commitment is **in force on day `d`** iff:

```
deleted_at IS NULL   OR   pacific_date(deleted_at) > d
```

So the deletion day itself, and every day after, is **not in force**;
every day before is unchanged.

⚠️ This is deliberately the *same* rule `api_routes/widgets/gauges.py:118`
already applies to an Allowance's `archived_from` (`archived_from >
today`). Adopt that spelling on purpose — a deletion **is** an archival
whose boundary is the deletion day, and having the two disagree by one
day would be a bug nobody would ever find.

Why the deletion day is excluded rather than included: deleting a Habit
you have not done today must not manufacture a miss for the day you gave
up on it. And when you *had* already completed it, excluding the day
removes it from `satisfied` and `required` together, so the day's ratio
is unaffected — nothing is lost by excluding it, and a false miss is
created by including it.

## D2 — ⚠️ `deleted_at` is UTC; the comparison is in Pacific

`deleted_at` is written as `strftime('%Y-%m-%dT%H:%M:%fZ','now')` — an
**ISO-8601 UTC** timestamp. Period boundaries are Pacific
([LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md)),
so the timestamp MUST be converted before its date is compared.

A naive `deleted_at[:10]` prefix comparison is **wrong**, and wrong in
the common case, not an exotic one. Real row from the live database:

```
deleted_at = '2026-09-06T05:56:01.483Z'
  as UTC     -> 2026-09-06 05:56
  as Pacific -> 2026-09-05 22:56     <- the actual day it happened
  naive[:10] -> '2026-09-06'          <- WRONG, one day late
```

Anything deleted between 5pm and midnight Pacific lands on the following
UTC date. Use `core.periods.PACIFIC`, which already exists for exactly
this.

Do not add a new timezone constant.

## D3 — one shared helper, `core/liveness.py`

New module, small, no other responsibility:

```python
def in_force_on(conn, table: str, entity_id: int, day: date) -> bool
```

`table` is the base table name (`"habit"`, `"allowance"`, `"goal"`,
`"item"`). Return `True` when `deleted_at IS NULL`, else
`pacific_date(deleted_at) > day`.

⚠️ `table` is interpolated into SQL, so it MUST be validated against a
frozenset of the four permitted names and raise on anything else — never
formatted in unchecked, even though every current caller passes a
literal.

Cache per call-site if profiling demands it; do not pre-optimise.

## D4 — `core/economy_fold.py`: filter events, not entities

⚠️ **Do not drop the entity from the walk.** A Habit deleted on 2026-09-20
must keep every XP event it earned on 09-01..09-19; dropping it from
`_all_habit_ids` would erase that history — the exact closed-period
erasure [LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
exists to prevent, and a strictly worse bug than the one being fixed.

`PricedEvent` already carries `entity_kind`, `entity_id` and `on`, so
this is **one filter in `_all_events`**, covering habits, allowances,
goals and Tasks uniformly — not four separate ones:

```python
def _in_force(e: PricedEvent) -> bool:
    return in_force_on(conn, _TABLE_FOR[e.entity_kind], e.entity_id, e.on)
```

`EconomyEntityKind.TASK` maps to the **`item`** table; the other three
map to their like-named tables. Apply to `earned`, `forgone` and
`breaks` alike.

## D5 — `core/heatmap.py`: filter at the verdict, keyed on the closing day

Three call sites, each already knows the day `d`:

- `_habit_verdicts_closing_on` — skip a habit_id not `in_force_on(..., d)`
- `_allowance_verdicts_closing_on` — same
- `_dated_tasks_due_on` — currently `SELECT kind, status FROM item`
  with no `deleted_at` check at all; same treatment

⚠️ Filter on the **period's closing day `d`**, never on `date.today()`.
Filtering on today would re-erase history the moment the entity is
deleted, which is D4's failure mode wearing a different hat.

## D6 — what must not change

`core/habits.py:64`, `core/goals.py:69`, `core/allowances.py:56` and
`core/items.py:212` all do `SELECT * FROM <table> WHERE id = ?` without
a `deleted_at` filter. **Leave them alone.** They are single-entity
fetches whose callers legitimately need to read a soft-deleted row (to
undelete it, to render its history, to refuse an operation on it). This
ticket is scoped to the two *folds* that enumerate commitments.

## Tests — and how each is proven

⚠️ CLAUDE.md: *a test that cannot fail is not coverage.* Every test below
must be shown to fail against the current code, then pass. State that
evidence in the report.

1. **The reported bug.** Daily Habit, completed daily. Soft-delete it.
   Assert a day **after** the deletion no longer counts it —
   specifically that a day on which every *other* commitment was met now
   marks `ALL_SATISFIED` where it previously marked `PARTIAL`. ⚠️ Assert
   the *mark*, not a verdict count: a count test passes trivially and
   proves nothing about what the user sees.
2. **History is preserved.** Same fixture: assert a day **before** the
   deletion has the identical mark before and after the delete. This is
   the test that catches a careless `deleted_at IS NULL` fix.
3. **The deletion day itself** is not in force (D1's boundary).
4. **The Pacific conversion.** Set `deleted_at` to a UTC timestamp whose
   Pacific date is the *previous* day (e.g. `'2026-09-06T05:56:01Z'`)
   and assert the boundary falls on 09-05, not 09-06. ⚠️ This test must
   fail against a `deleted_at[:10]` implementation — that is the whole
   point of it.
5. **Economy: forgone stops accruing** after deletion, and **earned XP
   before deletion is unchanged**. Two assertions, one fixture.
6. **A deleted dated Task** stops being counted by `_dated_tasks_due_on`.

## Out of scope

Backfilling or repairing existing data. The folds are computed on every
read, so fixing the fold fixes every historical figure at once — there is
nothing stored to migrate.
