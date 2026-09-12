# 68 — A compound dish was split into its fillings

Status: shipped 2026-09-12
Reported by: the user — *"I tried 1 bacon, egg and cheese burrito and it broke the foods down individually rather than a combined one"*

## What it logged

```
1 x bacon    80 cal ·  6 g
1 x Egg      70 cal ·  6 g
1 x cheese  113 cal ·  7 g
            263 cal · 19 g
```

**The burrito is missing.** No tortilla at all, and the fillings priced
at raw-ingredient sizes — so a ~520-calorie breakfast was recorded as
263, and the day's calorie gauge under-counted by half a meal.

## Cause — my own instruction from [57](57-one-thing-eaten-satisfies-several-commitments.md)

> *"Emit exactly one food operation per distinct food/drink named, even
> in a list ('eggs and a banana' → two food operations, not one)."*

Correct for two things eaten. Wrong for one dish whose **name** happens
to contain commas and "and". The rule could not tell a list of meals from
a list of fillings, so it split on punctuation.

## D1 — the test is separate things eaten, not separate words

```
"eggs and a banana"                -> 2 foods (two things eaten)
"a coffee and a protein bar"       -> 2 foods
"bacon, egg and cheese burrito"    -> 1 food, named in full
"sausage, egg and cheese sandwich" -> 1 food, named in full
"chicken and rice bowl"            -> 1 food
```

A trailing dish word — burrito, sandwich, wrap, bowl, salad, pizza,
curry, roll, plate — means the words before it describe that dish.

⚠️ **When in doubt, keep it whole.** The two failures are not
symmetrical: an over-long name still resolves, or gets estimated as a
dish by [67](67-ui-month-calendar-leaner-marks-and-validated-food-lookups.md)'s
decomposition; a wrongly split one silently under-counts and nothing ever
says so.

Verified after the change — compound dishes stay whole, genuine lists
still split:

```
'1 bacon, egg and cheese burrito'     -> ['bacon, egg and cheese burrito']
'1 sausage, egg and cheese sandwich'  -> ['sausage, egg and cheese sandwich']
'2 eggs and a banana'                 -> ['Egg', 'Banana']
'a coffee and a protein bar'          -> ['coffee latte', 'Protein Bar Crunch']
```

## D2 — a stronger model, for nutrition only

> *"should we increase the intelligence of the model only for food related logging?"*

`OPENROUTER_FOOD_MODEL` — optional, unset by default, used **only** by
the nutrition lookup.

The split is deliberate. The **classifier** runs on every message and is
the entire per-message cost (04 D9); upgrading it multiplies the main
cost driver, and every bug found there has been a *prompt* bug a bigger
model would not have fixed — this one included. The **lookup** fires only
for a food not yet in the table (rarer as the table fills) and is the one
call where reasoning maps straight onto number accuracy.

⚠️ **Honest measurement: the prompt fix did the work, not the model.**

```
                 bacon, egg and cheese burrito
  before              263 cal · 19 g   (split, tortilla missing)
  haiku, fixed        520 cal · 18 g
  sonnet-5, fixed     600 cal · 31 g
```

263 → 520 is the prompt. 520 → 600 is the model, and both are defensible
figures for that sandwich. Worth having for a few rare calls; not worth
presenting as the fix.

## Not reproduced: the brushing claim

> *"and also kept logging in brushing too"*

Checked every Brushing Entry ever written. They run exactly **two per
day**, matching the floor of 2/day, and **today has none at all** — the
food messages produced only Food operations when replayed. Nothing
spurious found. Flagging rather than silently closing it: if it happens
again, the message that caused it is what to capture.
