# 107 — The workout log and the frozen Session

Status: ✅ **SHIPPED 2026-10-03** — `e682ff1` `70ba3a3` `0d7dc1b` `941426c`

> The Exercise library (584 rows), the Program/Card/Slot model with the frozen prescription, 24 HTTP routes, and the `/train` grid.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **ready-for-agent** — designed 2026-09-27, grilled with the user
Resolves: [71](./71-design-ingesting-a-workout-log-the-user-keeps-elsewhere.md)
Settles: [LVTM-0032](../../docs/adr/0032-a-session-freezes-the-next-card-in-the-rotation.md)
Blocks: 108, 109, 110, 111, 112, 113 — **build this first**
Depends on: nothing

The foundation of the training feature: a reference library of Exercises, a
mutable **Program** of **Cards**, and an append-only **Session**/**Set** log
that freezes what it was asked to do.

## What changed from ticket 71

71 assumed a spreadsheet the user keeps elsewhere, ingested by a script. The
user now wants the opposite: **the app prescribes and the user logs in place**,
editing the prescription down to what they actually managed. 71's CSV import
survives only as an optional backfill path (ticket 71 is otherwise resolved by
this one).

⚠️ 71's load-bearing constraint is **overturned**, deliberately. It concluded
*"an imported workout earns nothing"* — correct for a spreadsheet row typed
after the fact, wrong for a prescription written in advance and graded against.
See [LVTM-0034](../../docs/adr/0034-session-completeness-re-prices-the-habits-unit.md)
and ticket 109; the economy work is **not in this ticket**, which must leave
`core/economy_price.py` untouched.

## The Exercise library

Seeded from [`yuhonas/free-exercise-db`](https://github.com/yuhonas/free-exercise-db)
— 876 rows, Unlicense (public domain), verified live 2026-09-27. Fields used:
`name`, `primaryMuscles`, `secondaryMuscles`, `force`, `mechanic`, `equipment`,
`level`, `instructions`, `images`.

`scripts/exercises.py import <path>` — **deterministic, no LLM anywhere**,
exactly `scripts/foods.py`'s shape, validating as it goes and idempotent on
re-run (natural key: the dataset's own `slug` id).

⚠️ Filter to `category = 'strength'` on import (584 of 876). The rest are
stretching, plyometrics, strongman and olympic lifts, and LVTM-0035 refuses to
let them near a Slot.

⚠️ `muscle` and `equipment` are **fixed enums validated at the import
boundary** — the dataset's 17 muscles and 12 equipment classes, written to a
CHECK constraint. An off-list value must fail the import, never reach storage.

## Schema (migration `0028_training.sql`)

```sql
exercise            (id PK AUTOINCREMENT, slug UNIQUE, name, force, mechanic,
                     equipment, level, cues_json, images_json, demo_url,
                     deleted_at)
exercise_muscle     (id PK AUTOINCREMENT, exercise_id, muscle, role
                     CHECK (role IN ('primary','secondary')))

program             (id PK AUTOINCREMENT, area_id, habit_id, name, active,
                     created_at, deleted_at)
card                (id PK AUTOINCREMENT, program_id, name, position,
                     deleted_at)
slot                (id PK AUTOINCREMENT, card_id, exercise_id, position,
                     target_sets, rep_lo, rep_hi, load, deleted_at)

session             (id PK AUTOINCREMENT, program_id, card_id, occurred_on,
                     opened_at, finished_at, source, deleted_at)
prescribed_set      (id PK AUTOINCREMENT, session_id, exercise_id, position,
                     target_sets, rep_lo, rep_hi, load)          -- FROZEN
logged_set          (id PK AUTOINCREMENT, session_id, prescribed_set_id,
                     set_no, reps, load, source, voided_at)
session_rir         (id PK AUTOINCREMENT, session_id, prescribed_set_id,
                     rir CHECK (rir IN (0, 1, 3)))   -- 0 / 1-2 / 3+
```

Plus `_live` views for every soft-deletable table, per
[LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md).

⚠️ `load` is a **scaled integer** ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)):
22.5 lb is `225`. Never a float, in any of the three tables that carry it.

⚠️ `AUTOINCREMENT` on every table. None of these is a singleton config table,
so the `economy_state`/`bot_offset` exception does not reach them.

⚠️ `prescribed_set` is deliberately **not** soft-deletable and carries no
`deleted_at`. It is frozen history; removing a Slot from a Card must not reach
it. Editing it after the day closes is a Correction (LVTM-0025), handled in
ticket 109, not here.

## The ring

```python
def next_card(conn, program_id) -> Card:
    """Cards in `position` order; index = finished sessions % len(cards)."""
```

A **fold**, never a stored cursor. Void a Session and the ring rewinds by
itself. `finished_at IS NOT NULL` is the advance condition — an abandoned
Session does not advance the ring.

⚠️ At most one Session may be open per `occurred_on`. Opening a second must
return the existing one, not create a duplicate — this is the single most
likely source of silent corruption here, the same hazard 71 named about
re-import.

## `/train`

A route **outside the view grammar**, exactly `/inbox`'s precedent — no
bottom-bar slot, so [LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md)'s
three slots are untouched. Reached from:
- the **Gym Habit row on `Today`** (the act surface, LVTM-0020), and
- a row on the **Fitness Area page** (the review surface).

⚠️ It is **not** an Area page and must not be built as one —
[LVTM-0017](../../docs/adr/0017-every-area-page-is-the-generic-layout.md) says
every Area page is the one generic layout, and a live set logger is neither
generic nor a review surface.

The grid, per the mockup agreed with the user:

- One block per `prescribed_set`, showing `target_sets × rep_lo-rep_hi @ load`.
- Tappable set chips; a number pad seeded with `rep_hi` so the common case is
  one tap.
- Per-exercise RIR as three buttons (`failed` / `1-2 left` / `3+ left`) on the
  last set.
- A running `N of M sets` footer and a **Finish** action that writes
  `finished_at`.
- `ⓘ form` and `⊘ not available here` per exercise (tickets 111 and 112).

⚠️ **Sodium instrument, and every figure in IBM Plex Mono with tabular
numerals** ([LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)).
A weight in the text face is a bug. `--good` for a completed exercise; `--bad`
is **not** used here — an unfinished set is not a breach.

⚠️ **No `+N more`.** An unlogged prescribed set is an outstanding obligation,
so [LVTM-0021](../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md)
forbids truncating it. The page has no fixed height.

## Deliberately not in this ticket

- **Progression** — ticket 108. `load` on a new Card is whatever the Program
  says; nothing recomputes it yet.
- **Economy** — ticket 109. `core/economy_price.py` is untouched.
- **Coverage** — ticket 110.
- **Telegram logging** — the user chose web-only for now. LVTM-0009 permits it
  later (a Set is an event), but `bench 3x8 @135` is a new classifier shape and
  [46](./46-issue-the-same-phrase-classifies-two-ways.md) is already open.
- **Any LLM call.** There are none in this ticket.

## Tests

⚠️ *A test that cannot fail is not coverage* — prove each by reintroducing the
bug and watching it fail, and re-check every `monkeypatch` targets the module
the function is **called from**.

1. **The freeze holds.** Open a Session, finish it, then edit the Card's Slot
   (change load, change exercise, soft-delete it). Re-read the Session — every
   `prescribed_set` unchanged. *Mutant: join through `card` instead of reading
   `prescribed_set`; the test must fail.*
2. **The ring is a fold.** Finish A, B, C, A. Void the second Session; the next
   card returns to B. *Mutant: store a cursor column.*
3. **The ring ignores dates.** Finish Card A on Monday, skip nine days, open a
   Session — it is Card B. No date arithmetic anywhere in `next_card`.
4. **An abandoned Session does not advance.** Open without finishing; the next
   open returns the *same* Session, same Card.
5. **One open Session per day.** Two concurrent opens yield one row.
6. **Import is idempotent.** Run `scripts/exercises.py import` twice; row count
   and `sqlite_sequence` unchanged, no duplicate slugs.
7. **Import rejects an off-list muscle and an off-list equipment class**, and
   writes nothing on rejection.
8. **Import drops non-strength categories** — 584 rows land, the stretches do
   not.
9. **`load` is never a float.** Round-trip `225`; assert the column type and
   that no code path divides into a float.
10. **Nothing folds over the training tables yet.** Build a Session with logged
    sets and assert XP, the heatmap Mark for that day, and every streak are
    *byte-identical* to the same fixture without it. ⚠️ Read ticket 58's
    mutation-testing note first: its equivalent test passed against a real
    mutant because the Level is a stored high-water and the heatmap range
    missed the week-closing day. Use a **fold** figure that can move, over a
    range that includes the period boundary.
