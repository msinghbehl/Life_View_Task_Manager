# 113 — Removing a logged item removes all of it

Status: **shipped**
Asked for by: the user, 2026-10-02

> *"I had logged an extra office coffee but I couldn't remove it from the
> calories logged since it was clubbed ... we should have a way to remove
> the items in there and they should also clear from calories and protein
> too."*

## The bug, in the live data

One food capture writes two or three **independent** Entry rows —
calories, protein, and since ticket 97 one per linked COUNT Allowance.
Nothing tied them together: they shared a `note` and a `created_at`
within ~50ms and that was all.

So the undo removed a **third** of the thing:

```
841  1 COUNT    -> Caffeine     VOIDED 23:17:36   (the user's undo)
839  100 CAL    -> Calories   still live        (orphaned)
840  3 GRAMS    -> Protein    still live        (orphaned)
```

The Caffeine cap read a correct 3 while 400 calories of coffee sat on a day
that had had 300. The same user had already hand-voided a Chobani
calories/protein pair **64 minutes apart** — the workaround that proves
the gap was being felt before it was reported.

## The fix

Migration `0034` adds `entry.log_group`; `write_food_entries` stamps one
id across everything a single capture writes; `void_entry` voids the
whole group and **returns what it voided**, so the UI can say "removed 3"
rather than silently moving three gauges on one tap.

⚠️ **Not a heuristic.** Grouping on `(note, created_at within a second)`
would have needed no migration and would have been wrong the first time
two identical coffees were logged in the same second — which is exactly
what this user does. Pinned by
`test_two_identical_logs_in_the_same_instant_stay_separate`.

⚠️ **The NULL trap.** All 857 pre-existing Entries carry
`log_group IS NULL`, as does every manual single-Allowance Entry.
`log_group = NULL` matches nothing in SQL — but a rewrite to `IS`
semantics would match them **all** and void the entire history on one
tap. `TestTheNullTrap` exists for that, and mutation-testing it with
`IS ?` fails exactly those tests.

⚠️ `DELETE /entries/{id}` now answers **200 with a body** rather than
204, since 204 cannot carry the count. Ticket 90's tests were updated
with the reason rather than the number.

## Today's state, repaired

```
Caffeine      3 of 3     (was already correct)
Calories    the orphaned 100 cal and 3 g removed
```

## Two things found while doing this

⚠️ **The repo had moved on and I collided with it.** Migrations
`0028`–`0033` and tickets 107–112 (the whole training/exercise feature)
landed outside this session; the live schema was at **33**, not 27. My
migration was numbered `0028` and broke 1741 tests on a
`schema_version.version` UNIQUE constraint before being renumbered to
`0034`. Check `MAX(version)` before numbering, not the last migration
this session happened to write.

⚠️ **LVTM-0030 shipped, which falsified ticket 105's code.**
`core/effort.py` carried a copy of the consistency curve with a note
saying to delete it the day `core.economy_price` took ownership; ticket
59 did exactly that. The copy is gone and the module now delegates to
`core.economy_price.consistency`.

Worse, 105's `test_no_xp_is_actually_scaled_by_it` was **still passing**
— `price` had gained `streak_entered: int = 0`, so calling it without the
argument gave `Consistency(0) = 1` on both sides and compared equal. A
test asserting something that had become false, green, for a reason
unrelated to its claim. Replaced with `test_xp_now_really_does_compound`,
which passes `streak_entered` explicitly so it cannot go quiet the same
way.

## Proof

```
MUTANT void only the tapped row (the bug)      6 failed
MUTANT NULL groups match each other            2 failed
full suite                                  3737 passed
```
