# 109 — A graded gym session

Status: ✅ **SHIPPED 2026-10-03** — `2d6abeb`

> Session completeness re-prices the Gym unit. ⚠️ **An Opus validator BLOCKED the first implementation** after 42 mutants: `void_session` had no repair hook and could RAISE XP — deleting the record of a bad session gave full marks. Both defects fixed and verified.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **ready-for-agent** — designed 2026-09-27
Settles: [LVTM-0034](../../docs/adr/0034-session-completeness-re-prices-the-habits-unit.md)
Depends on: **107**

⚠️ **The only ticket in this feature that touches the economy.** Read
[LVTM-0034](../../docs/adr/0034-session-completeness-re-prices-the-habits-unit.md)
and [LVTM-0030](../../docs/adr/0030-consistency-re-prices-the-unit.md) in full
before starting. The pattern is already in the codebase; copy it rather than
inventing a second one.

## The change

One multiplication, inside `core.economy_price.price`, beside `Consistency`:

```
price(entity, as_of_date, met)
    = rate(as_of) x Weight(as_of) x Consistency(streak_before) x Completeness(session)

Completeness = 1                                   no prescription exists
             = min(1, logged_sets / prescribed_sets)  from the FROZEN prescription
             = 0                                   Session never opened, Program active
```

- Applies on **both branches of `met`**, exactly as `Consistency` does — that is
  what keeps LVTM-0013's Forgone mirror intact by construction.
- Reads `prescribed_set`, **never** `slot` through `card`
  ([LVTM-0032](../../docs/adr/0032-a-session-freezes-the-next-card-in-the-rotation.md)).
- ⚠️ `PricedEvent.xp` is already moving to `Fraction` in ticket 59. A
  `Completeness` of `12/18` is a `Fraction`, not a float. **Check 59's state
  before starting**; if it has not landed, this ticket must not introduce a
  float into the economy to get there.

## What must NOT change

- ⚠️ **The Streak does not grade.** The Gym Habit's period verdict stays
  `completions_that_week >= target`. You went, so it counts.
  `core/economy_habit_units.py` already documents why pricing and streaking may
  read one log two ways.
- ⚠️ **No new XP event kind, no new `xp_rate` row.** Grading re-prices an
  existing unit. A `session_completed` rate would be the bonus LVTM-0034
  refused.
- ⚠️ **Nothing existing is re-priced.** `Completeness = 1` wherever there is no
  prescription, so every non-gym unit and every pre-Program gym day keeps its
  exact value. A regression test must assert this over the real date range.

## The heatmap follows

[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md): the two can
never disagree. `mark(day) = satisfied ÷ required` takes the same fractional
contribution, so a half-finished Session darkens its cell less than a complete
one. Route this through `core/repair_hooks.py` — **every** write path that can
move a Session (finish, void a set, Correct a prescription) must re-fold the
Mark and the coaching note, not just the happy one.

## The Weight bump

The user asked that a complete Session be worth more than a bare tick is today,
and on 2026-09-29 chose **weight 3 — 15 XP for a full Session**, the CHECK
constraint's maximum. ⚠️ Training therefore becomes the loudest thing in the
economy: verify what it does to `Growth`'s Area-share chart before calling this
done, because Fitness already holds four Habits and five Allowances and this
triples one of them. If the chart becomes unreadable, that is a finding, not a
surprise — say so rather than silently retuning the weight.
`entity_weight` is **empty** (everything defaults to 1) and `weight` is
CHECK-constrained to `1/2/3`, with `habit_completion` at 5 XP. So:

```sql
INSERT INTO entity_weight (entity_kind, entity_id, weight, effective_from)
VALUES ('habit', 7, 3, '<next boundary>');   -- Gym: 15 XP a full session
```

⚠️ `effective_from` is the **next boundary**, never today — the Gym Habit is
`n_per_week`, so that is the next anchored week, or re-pricing fires against
completions already logged under the old weight. ⚠️ Never overwrite the row;
append a new one.

## Correcting a closed Session

Editing a finished Session's frozen prescription is the one remaining route to
the self-reported-magnitude loophole: lower yesterday's denominator, score full
marks. It is therefore a **Correction**, not a silent edit
([LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)),
and it must:
- be visibly labelled as a Correction, never inferred from the size of the edit;
- route through `core/repair_hooks.py` so `xp_high_water` can **fall**;
- be distinct in the UI from **backfilling** a Session that was never logged,
  which is the other act and **may never lower anything**.

## Tests

1. **12 of 18 sets pays 12/18 and forgoes 6/18**, as `Fraction`, on both
   branches.
2. **A full Session pays exactly `rate × Weight × Consistency`** — grading
   introduces no uplift of its own.
3. **A bigger card cannot pay more.** Same logged sets, prescription doubled →
   XP *falls*, never rises. *This is the LVTM-0014 regression test.*
4. **An unopened Session on a ticked gym day pays zero**, and the Forgone row
   names *"Session not logged"*.
5. **Backfilling that Session later restores the XP in full**, and the Mark and
   streak move with it. *Mutant: gate the restore on a date window.*
6. **The Streak is untouched by a bad Session** — 3 attended weeks, all
   half-finished, streak still 3.
7. **The Mark grades with the XP.** Assert the day's Mark state changes between
   a full and a half Session, over a range **including the week-closing day**
   (ticket 58's mutation lesson).
8. **Nothing pre-Program moved.** Snapshot every XP figure over
   2026-09-07 → the Program's start, before and after; byte-identical. ⚠️ Give
   the snapshot its **own `today`** — a shared one makes in-progress days read
   as total failures.
9. **A Correction may lower `xp_high_water`; a backfill never does.** Both
   directions, asserting the stored value.
10. **Every write path re-folds.** Finish, void-a-set, and Correct each
    re-generate the coaching note and re-route `xp_high_water`. *Mutant: wire
    only `finish`; the other two must fail.*
