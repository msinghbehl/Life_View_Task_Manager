# 123 — Not available at my gym

Status: **shipped** — committed in `1e59a6a` (2026-10-11). The note's own 2026-10-12 date postdates the commit.
Asked for by: the user, the night before starting to train

> Start training tomorrow; does not yet know what the apartment gym has.
> Wants to **tap to exclude the specific exercise**, read the list back,
> and tell me so I can swap those Slots.

(Numbering: the brief said 122 / migration `0037`; both were taken by
[122 — the week can start on Monday](../shipped/122-the-week-can-start-on-monday.md)
by the time this was built, so this is ticket **123**, migration **0038**.)

## Why the equipment class was too blunt

`/train`'s ⊘ (ticket 112b) flipped a whole **equipment class** in
`core.training.equipment`. A gym that has machines but no lying leg curl cannot say
that: marking `machine` unavailable writes off 10 of 27 Slots at once, when
the truth is one. The class inventory is the right grain for *"what could
I suggest"* (ticket 110's swap offer filters on it) and the wrong grain for
*"what did I actually find on the floor"*.

## What this replaces, and what it does not

- **Replaces** what the ⊘ **button** does: it now flags the single
  **exercise** (`exercise_unavailable`, migration `0038`) and the
  confirmation names it — *"Lying Leg Curls marked unavailable here — tap ⊘
  again to bring it back."*
- **Does not touch** `core/training/equipment.py`, `GET/PATCH /equipment`, the
  inventory, or the swap suggestion's filter on it. The feature stays; only
  the button was repointed.
- Adds `GET /exercises/unavailable`, `PATCH /exercises/{id}/availability`,
  and a short, quiet **Not at my gym** list on the Fitness Area page (empty
  renders nothing) with a *bring back* control per row.

## ⚠️ Nothing auto-swaps

Flagging is **a note for later**, never an edit. The user reads the list
and a human decides which Slots to swap. LVTM-0035 says the band **audits** a
Program and never **generates** one; LVTM-0032 says a Session froze its
prescription and nothing may rewrite it. So an excluded exercise **still
renders its frozen Slot in an already-open Session**, and the Program is not
changed. Swap suggestions do not (yet) skip flagged exercises either — that
would be the first step toward the band deciding, and is a separate call.

## LVTM-0024's test

Does any closed-period fold read `exercise_unavailable`? **No.** It is a
live planning aid, not something `mark(day)` reads — so a plain table is
correct, not a version side-table. A row can be deleted (an exception to
"never hard-delete": nothing references it by foreign key and no history is
derived from it).

## Idempotence, and no false success

`mark_unavailable` / `mark_available` return whether anything changed.
Marking twice never duplicates (`exercise_id` is `UNIQUE`) and the route
answers **400**, never `{"ok": true}`, for a write that changed nothing
(CLAUDE.md). 404 precedes 400; `unavailable`/`note` are `Any`-typed with
`extra="forbid"`.

## Not done

- No note field in the UI (the column and API accept one).
- Swap suggestions do not exclude flagged exercises.
- The unused `useEquipment` / `useSetEquipmentAvailable` hooks remain for
  the equipment feature; no UI calls them now.
