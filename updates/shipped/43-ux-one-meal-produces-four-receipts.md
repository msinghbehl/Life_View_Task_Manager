# 43 — UX: one meal produces up to four receipts, and the same food classifies inconsistently

Status: needs-triage
Severity: low — nothing is wrong, but food is the highest-frequency
capture path and this is what it feels like several times a day
Found by: three-week synthetic user simulation

## D1 — receipt volume

```
"two eggs and a banana for breakfast"
→ ✅ Entry #1 140 CALORIES → Calories / Calories  2360 left
  ✅ Entry #2 12 GRAMS → Protein / Protein  138 left
  ✅ Entry #3 121 CALORIES → Calories / Calories  2239 left
  ✅ Entry #4 1 GRAMS → Protein / Protein  137 left
```

Four Telegram messages for one breakfast. Each is individually correct
and the arithmetic is right — this is
[34](../in-progress/34-spec-food-table.md) D2 working exactly as
specified (one Entry per food per unit, because an Entry carries one
unit).

But D2 governs the **writes**, not the **receipts**, and nothing requires
them to be one-to-one. The intermediate gauge readings (`2360 left`, then
`2239 left`) are noise: only the last value is true, and the first two
are transient states of the same meal.

One receipt naming the meal and its totals says more in a quarter of the
space:

```
✅ Breakfast logged — 261 cal, 13 g protein
   Calories 2239 left · Protein 137 left
```

⚠️ The four Entries must stay four Entries. This is a presentation
change only.

## D2 — the same food classifies two different ways

```
2026-09-08  "2 coffees today"    → Entry to the Caffeine cap. No food lookup.
2026-09-27  "3 coffees, bad day" → Entry to the Caffeine cap,
                                   PLUS a food-table proposal for "coffee"
                                   (2 cal, 0 g protein per cup)
```

Identical in substance; handled differently. The second also asks the
user to permanently add black coffee to their food table at 2 calories —
technically true, practically noise, and a ✅ they should not have been
asked for.

Neither behaviour is *wrong*, which is the problem: the user cannot
predict which they will get.

Worth deciding: should a food that resolves cleanly to an existing
**Allowance** by count (coffee, fruit servings) also trigger a nutrition
lookup? A rule like "no lookup when the message already resolved to a
COUNT Allowance of the same name" would settle it, but needs checking
against the case where both genuinely matter (a protein shake counts
against a habit *and* has 30g of protein).

## Not a defect

Recording, for whoever picks this up: the food path was the
**best-performing** part of the simulation. Unknown foods (salad,
chicken burrito, peanut butter) were looked up, priced sensibly,
gated behind ✅, and written correctly on confirmation; known foods
resolved from the table with correct multiplication (2 slices of bread →
240 cal / 10 g, exactly 2×). Nothing here is urgent.
