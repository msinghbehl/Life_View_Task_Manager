# LVTM-0011 — A measured Goal folds a Reading log; sum and level are folds, not kinds

> ⚠️ **Amended by [LVTM-0041](./0041-a-level-goal-reads-its-weekly-average.md):** a `level` Goal's
> `current` is no longer "the latest live Reading" (below); it is the weekly average of the latest
> completed Pacific Monday–Sunday week. `sum` is unchanged, and so is everything else in this ADR.

Decided 2026-08-29 in
[13 — Measured Goals](../../updates/shipped/13-measured-goal-reading-log.md)
(D1/D2/D3). **Closes the last hole in
[LVTM-0006](./0006-nothing-derived-is-stored.md)** — `current_value` was the
one derived number still stored — **and repairs
[01 D3](../../updates/shipped/01-domain-model-task-goal-habit.md)'s progress
formula, which was wrong for a level.**

**A Goal with a numeric measure owns an append-only `Reading` log. Its
current value is folded from that log, never stored. `sum` and `level` are
two folds onto one number, not two kinds of Goal.**

```
Goal     { …, start_value?, target_value?, unit?, measure_kind?: sum|level }
Reading  { id, goal_id, amount, date, note?, created_at, deleted_at? }

current  =  level → latest live Reading  (or start_value if none)
            sum   → start_value + Σ live Readings

progress =  (current − start_value) / (target_value − start_value)
```

## Why the log wins, and it is not the chart

The obvious argument is that a weight *chart* needs history and a single
overwritten column has none. True, but weak — it prices a schema rule
against a feature, and features get cut.

The real argument is that **`current_value` was the only column in this
schema where writing a new fact destroys the old one.** Entries, Completions
and the Ledger all append; a bad row is voided and stays readable
([LVTM-0002](./0002-stable-ids-and-soft-delete.md)). Overwriting `200` with
`197.5` is a hard delete wearing an `UPDATE`.

That distinction decides the pricing. The log is justified whether or not a
chart ever ships — which is what made the chart a *separable* call. It ships
(13 D6, the kit's eighth widget), but as a consequence, not a justification.

Concretely, the log buys three things the column could not, all free from
rules already in force:

| | Column | Log |
|---|---|---|
| Mistyped `1820` for `182.0` | overwrite again; the true reading is gone | void it; the fold skips it |
| "Weighed 182 on Tuesday" | rewrites the present as if it were then | lands on Tuesday; the next fold reads differently |
| "Why am I 12.5% there?" | *because the column says so* | because these six readings say so |

## The reframing: sum and level are folds

Ticket 10 built **Entries** to add up — correct for dollars, calories and
minutes, where each Entry is a transaction and the total is their sum. Body
weight is not a sum, it is a **level**: you weigh 200, then 197.5, then 195,
and each reading *replaces* the last. Summing weigh-ins is nonsense.

That looked like two progress subsystems. It is not. Both fold a log to a
`current`, and one formula reads progress off it. What needed naming was the
**fold**, not the Goal — so `measure_kind` is one boolean inside 01 D3's
numeric rung, not a fourth rung and not a declared measure *type* (which D3
rejected, and which this does not reintroduce; the ladder still resolves
itself).

`start_value` is what makes one formula cover both directions. The
denominator goes negative for a descending Goal and the arithmetic just
works:

| Goal | kind | start | target | current | progress |
|---|---|---|---|---|---|
| Lose 20 lbs | `level` | 200 lb | 180 lb | 197.5 | 12.5% |
| Raise salary | `level` | 100k | 150k | 110k | 20% |
| Finish the book | `sum` | 0 pages | 300 | 40 | 13.3% |

This is the one place measured Goals differ from **Allowance**, which had to
declare `Cap` vs `Floor` explicitly. A bound is *compared* against, so
direction is a real property; a target is *interpolated* toward, so
direction falls out of the sign.

## Why `Reading` is not an `Entry`

They share a shape — `{amount, date, note}`, append-only, voidable — and the
ticket flagged the risk that they would quietly converge. Applying
[LVTM-0004](./0004-period-outcomes-not-a-merged-entity.md)'s test:

**An Entry is period-scoped; a Reading is goal-lifetime-scoped.** An Entry
drives `Remaining` against a bound inside a day, week or month, and periods
are independent with no rollover. A Reading drives a percentage toward a
target date, and there are no periods at all. Same shape, different
mechanic — which is exactly why Habit and Allowance stayed separate too.

Two consequences follow:

- **Exactly one Goal per Reading**, unlike Entry→Allowance's M2M. That M2M
  exists for *containment* — the same dollar bounded by both `Takeaways` and
  `Frivolous`. Goals have no containment, and the number's meaning depends on
  the target's `measure_kind`: `500 USD` aimed at both an emergency-fund
  `sum` and a net-worth `level` folds as *+$500* to one and *a net worth of
  $500* to the other.
- **A Reading stores no unit**; it inherits the Goal's, because 1:1 means a
  second copy could only ever disagree.

## For the next engineer

- **Changing a measured Goal's unit once Readings exist must be refused.**
  Every amount is a scaled integer in that unit's smallest increment
  ([LVTM-0007](./0007-amounts-are-scaled-integers.md)); reinterpreting them
  silently corrupts every past reading, and nothing about the rows looks
  wrong afterwards.
- **`start_value` is stored, and that is deliberate** — not a first Reading.
  A `sum` Goal starting at zero would otherwise need a pointless zero-reading,
  and no Goal would show progress until you had logged once. It is *setup*,
  so the web UI owns it
  ([LVTM-0009](./0009-bot-records-events-web-configures.md)).
- **Never derive a Reading from an Entry**, even when one event is genuinely
  both ("$500 into savings"). 01 D3 rules that Allowance adherence does not
  feed the Goal percentage, and deriving one from the other breaks it. The
  bot already returns a *mixed operation list*, so one message emits both
  rows — fuse at capture, never in the data.
- **Measured Goals do not streak.** Goals have no periods, so they have no
  period outcomes to run
  [LVTM-0004](./0004-period-outcomes-not-a-merged-entity.md)'s machinery
  over. A streak on a measured Goal means a **Habit** ("weigh in every
  Sunday") linked to it — free, since Habits already link to Goals M2M.
  Streaking the outcome instead would spend shields on physiology and streak
  ±2 lbs of water weight, which rewards weighing in at flattering moments and
  corrupts the log the chart reads from.
- **Nothing auto-closes on reaching the target.** Crossing 100% fires an
  event and pins the Goal; you answer it. A level bounces, and unlike a bad
  reading, an auto-achieved status is a *mutation* rather than an appended
  fact — undoing it is an edit, not a void.
- **Progress may exceed 100%.** Clamp the bar, never the number.
- This ADR completes a family with
  [LVTM-0006](./0006-nothing-derived-is-stored.md) and
  [LVTM-0010](./0010-views-are-scopes-not-stored-layouts.md): 0006 replaced
  stored period state with a fold over logs, 0010 replaced stored layout with
  a fold over the query, and this replaces the last stored derived value with
  a fold over readings. If a future change stores a *current* anything, that
  is the moment to reread all three.
