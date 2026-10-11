# 61 — Bug: an ambiguous food name silently picked the oldest food

Status: shipped 2026-09-08
Severity: **high** — wrote wrong nutrition with no signal
Reported by: the user — *"it wrongly added microsoft grilled chicken with 24 gm protein rather than 28"*

## What happened

Two servings of the work cafeteria's chicken were logged as
**Plain chicken breast** (110 cal / 24 g) instead of
**Canteen grilled chicken breast** (190 cal / 28 g). Nothing indicated a
choice had been made.

## Two causes

**1. The matcher guessed.** `core.food.lookup_by_name_or_alias` ended
with `return rows[0]`, on a query ordered `BY id` — so a loose match
meant *"the oldest food wins"*. `"chicken"` matches both foods; id 7 won.

⚠️ The module's own docstring already promised *"raises if multiple
matches (ambiguous and should ask which one)"*. The promise was written;
the code never kept it. It now raises `AmbiguousFoodError`, a
`ValueError` subclass so `bot_ops.execute` turns it into a Question
rather than silence.

A generic alias on an older row steals every later, more specific food —
`chicken breast` on food 7 does it to food 10, and `protein shake` on
`Whey protein` does it to `Bottled protein shake`.

**2. `microsoft` was not an alias at all.** Only `msft` was, so the
phrase matched nothing and would have gone to an external lookup.

## D1 — aliases are now editable

`core.food.edit_food` excluded `aliases` with no stated reason, so the
only way to teach the matcher a new name was to retire the food and add
it again. `scripts/foods.py edit --alias` now exists.

⚠️ Safe by construction: an Entry stores the amount resolved **at write
time**, never a `food_id` the fold dereferences later
([34](34-spec-food-table.md) D1). An alias is a matching hint, not a
record, so correcting one cannot rewrite history.

⚠️ It **replaces** the list rather than appending — documented in
[docs/manual/foods.md](../../docs/manual/foods.md), because silently
dropping the aliases that already worked is the obvious way to get this
wrong.

## Live data corrected

Backup taken first. The four wrong Entries voided and re-logged at the
MSFT figures; the day moved from 1122 cal / 99 g to **1282 cal / 107 g**.
