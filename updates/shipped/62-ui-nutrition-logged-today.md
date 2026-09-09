# 62 — UI: a nutrition log, so a wrong food can be found

Status: shipped 2026-09-08
Reported by: the user — *"I need a view of what all did get logged today along with its calories and proteins to ensure accuracy"*

## Why it was needed

A gauge answers *how much is left* and says nothing about which rows
produced it. [61](61-bug-an-ambiguous-food-silently-picked-the-oldest.md)'s
mis-resolved chicken — 110 cal instead of 190, twice — was invisible
until the day's total looked wrong, and by then there was no way to find
the row that caused it.

## D1 — nutrition only

⚠️ The first version listed **every** Entry, and it was immediately worse
than nothing: fluids, coffee counts and toothbrushings sat between the
foods and made the list too noisy to check against what you remember
eating, which is the only reason it exists.

Filtered to `CALORIES`/`GRAMS` Entries carrying a food capture's note.

## D2 — one row per food, with a quantity

The same food twice is **one row** with `2×` and the summed totals, not
two rows to add up by eye:

```
NUTRITION LOGGED TODAY            1,282 cal · 107 g
  Banana                     2×    242 cal ·   2 g
  MSFT Grilled Chicken       2×    380 cal ·  56 g
```

## D3 — the note is parsed server-side, in one place

`core.entries.nutrition_logged_on`. The food's name survives **only** in
the Entry's note, because [34](34-spec-food-table.md) D1 deliberately
refused a `food_id` column — an Entry stores what it resolved, never a
pointer the fold would dereference later. A note format parsed in two
places drifts, so the browser does none of it.

## Three grouping mistakes, each caught by looking at the output

Worth recording, because reasoning about them was not enough:

1. **Grouping by entry id showed every food twice.** One food writes one
   Entry *per unit* (34 D2), so a banana is two Entries with two ids.
2. **Grouping by note alone merged two bananas eaten hours apart** into
   one row reading `121 cal · 1 g · 121 cal · 1 g`.
3. **Keying on `created_at` did not work either** — the two Entries are
   written sequentially and their timestamps differ by milliseconds.

Also: `formatAmount` already appends the unit suffix, so a second label
printed `190 cal cal`.

## A test that could not fail, and how it was found

`test_only_food_entries_appear` originally passed with the
`unit IN ('CALORIES','GRAMS')` filter **removed entirely** — every
non-food row it used was rejected by the note pattern anyway, so the
filter under test was doing no work. It now includes a fluid Entry with a
food-shaped note (`"1 x Water"`), which only the unit filter can reject.
