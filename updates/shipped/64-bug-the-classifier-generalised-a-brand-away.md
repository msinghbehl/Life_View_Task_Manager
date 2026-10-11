# 64 — Bug: the classifier shortened a brand away, logging a different food

Status: shipped 2026-09-08
Reported by: the user — *"I tried the nurri protein shake in telegram and it still resolved to the ON whey protein scoop"*

## Not the matcher — the name it was given

[61](61-bug-an-ambiguous-food-silently-picked-the-oldest.md) fixed the
lookup, and the lookup was fine:

```
lookup_by_name_or_alias("nurri protein shake") -> Bottled protein shake   ✓
```

The classifier never sent that string. It sent **`"protein shake"`** —
which is an *exact alias* of `Whey protein`, so the lookup resolved it
correctly to the wrong food.

```
"nurri protein shake 1 can"  ->  food_name: "protein shake"
"had a nurri protein shake"  ->  food_name: "protein shake"
```

The prompt told it `food_name` was *"the singular food/drink name as
said"*, and it read that as licence to normalise a brand away.

## D1 — the model could not see the food table at all

Every other resolvable thing is listed in the prompt: Areas, Habits,
Allowances, Goals. Foods were **not**, so "which food is this" was pure
inference. This is the same defect [45](45-bug-a-named-weekday-resolves-a-day-late.md)
had with weekdays — the model was asked to derive something the prompt
could simply have told it.

Known food **names** (and aliases) are now listed, with the instruction
to copy the exact name when the message names one.

⚠️ **Names only — never calories or protein.** [34](34-spec-food-table.md)
D5 keeps nutrition resolution at write time precisely so the model cannot
invent numbers, and listing names does not weaken that. A test asserts no
figures reach the list, and it fails if they do.

## D2 — the rule stated positively

> ⚠️ **Never drop a brand or qualifier to reach a generic name.** "nurri
> protein shake" is NOT "protein shake": the second is a different food
> in the list, and shortening it logs the wrong calories and protein
> under a name that looks right.

That last clause is the danger. A wrong food that *reads* right is worse
than an unrecognised one, because nothing prompts you to check it — which
is how two servings of chicken sat at 110 cal for a day.

## Verified through the real capture path

```
"nurri protein shake 1 can"   ->  150 cal · 30 g   (Bottled protein shake)
"microsoft grilled chicken"   ->  190 cal · 28 g   (Canteen grilled chicken breast)
"a protein shake"             ->  still Whey protein — correct, it is that alias
"2 eggs and a banana"         ->  Egg, Banana
```

⚠️ Evidence, not a test. Tests cover the prompt's **content** — that
every live food is named, that no nutrition leaks in, that a retired food
is not offered — never that the model returns a particular answer, which
would be flaky and would verify the provider rather than this codebase.
