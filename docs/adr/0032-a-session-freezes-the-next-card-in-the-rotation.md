# LVTM-0032 — A Session freezes the next card in the rotation

Decided 2026-09-27 in
[107 — The workout log and the frozen Session](../../updates/backlog/107-the-workout-log-and-the-frozen-session.md),
resolving backlog ticket
[71](../../updates/backlog/71-design-ingesting-a-workout-log-the-user-keeps-elsewhere.md).
Answers the two questions that decide the whole schema: *which* card you get
today, and what stops last Tuesday's card changing when you edit the Program.

**A Program is a ring of Cards, advanced by completing a Session and never by
the date. A Session copies its Card's prescription onto itself at the moment it
opens, so the Program stays a plain mutable row and no version side-table is
needed anywhere in this feature.**

```
Program  -->  Card A  -->  Card B  -->  Card C  --+
                ^                                 |
                +---------------------------------+
                  advanced by FINISHING a Session

open_session(program)
    card = cards[ (sessions_finished % len(cards)) ]
    for slot in card.slots:
        INSERT prescribed_set (session_id, exercise_id,
                               target_sets, rep_lo, rep_hi, load)   <-- COPIED
```

## Why a rotation and not a calendar

The Gym Habit is already `n_per_week = 3` with **no weekday set**
(`habit_schedule_version` row 7). A Program keyed to weekdays would therefore
have to invent a schedule the commitment deliberately does not have, and would
then need an answer for a Tuesday you skipped: does Tuesday's card vanish, or
queue?

A ring needs no answer, because nothing is ever *due*. Miss two days and the
next Session is still Card B — you have trained less, which the Gym Habit's own
`n_per_week` verdict already prices, and nothing else is broken. This also
happens to be better practice than a calendar: the literature that matters here
is weekly **volume** per muscle, and
[Schoenfeld's 2019 update](https://pubmed.ncbi.nlm.nih.gov/30558493/) found no
independent frequency effect across 25 volume-equated trials. Which day you
trained a muscle is not a quantity this system should model.

⚠️ The ring position is therefore a **fold** — `sessions_finished % len(cards)`
— not a stored cursor. Void a Session and the ring rewinds by itself, per
[LVTM-0006](./0006-nothing-derived-is-stored.md). It is not a peak, so
[LVTM-0027](./0027-high-water-marks-are-stored-folds-are-not.md) does not
apply.

## Why the freeze replaces versioning, and does it more cheaply

[LVTM-0024](./0024-anything-the-closed-period-fold-reads-is-versioned.md) is
the constraint to clear: *a field is versioned iff `mark(day) = satisfied ÷
required` reads it.* Under
[LVTM-0034](./0034-session-completeness-re-prices-the-habits-unit.md) the fold
**does** read the prescription — it is the denominator of `Completeness` — so
the naive reading says every slot needs a `program_slot_version` side-table
beside `habit_schedule_version`.

It does not, because there is a second pattern in this repo that satisfies
LVTM-0024 by construction rather than by lookup. `0021_food.sql` states it:

> *The Entry stores the resolved amount, never a `food_id` that would
> dereference later, so correcting a food row leaves existing Entries
> untouched.*

A frozen prescription is the same move one entity over. LVTM-0024 needs the
closed-period fold to read an **immutable as-of-the-date value**; a version
side-table achieves that by remembering every value and resolving by date, and
a freeze achieves it by never having a second value to resolve. The freeze is
strictly cheaper: no `effective_from`, no next-boundary rule, no
`resolve_as_of` tie-break to get wrong — and that tie-break is a bug this repo
has already shipped twice.

The consequence is the good kind: **the Program template is freely mutable.**
Swap a slot, retune a rep range, accept a whole new block from the coach — last
Tuesday still knows it asked for `2×10 @ 12`, because last Tuesday holds its own
copy.

## What this forbids

⚠️ **Nothing may read a Session's targets through its Card.** The moment any
fold joins `session -> card -> slot` instead of reading `prescribed_set`, the
freeze is decorative and editing the Program silently rewrites history — the
exact failure `task_due_dates` (migration `0017`) was created to close, where a
plain mutable `due_date` column erased Forgone XP when an overdue Task was
re-dated.

⚠️ **Editing a Session's own frozen prescription after the day closes is a
Correction**, never a silent edit
([LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)). This is the
one remaining route to the self-reported-magnitude loophole LVTM-0034 otherwise
closes: lower yesterday's denominator and you manufacture full marks. Making it
a Correction makes it visible and re-folds the economy, which is the whole point
of having exactly two acts that move a closed verdict.

## Amended 2026-11-07 (ticket 129)

A Session freezes **the next prescription**, not the raw Slot values. Opening
a Session writes, for each Slot, `core.training.prescription.next_prescription`
-- the progression fold's verdict on that Card's last finished Session of the
Slot, or the Slot's own values when there is no history since the Slot was last
set by hand (LVTM-0033, amended). Once written, the frozen rows are unchanged
history exactly as before: nothing in the freeze reads a Slot back, and no
Session's targets are ever re-derived. `open_session` still re-validates every
value it freezes.
