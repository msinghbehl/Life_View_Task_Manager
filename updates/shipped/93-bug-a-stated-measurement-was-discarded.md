# 93 — Bug: a stated measurement was discarded

Status: **shipped**
Reported by: the user, 2026-09-19, from real use

> *"I tried to add a log for fried chicken around 50g per piece, 3 pieces
> and I don't think it logged this accurately."*

```
said:     "around 50g per piece", 3 pieces
learned:  "boneless fried chicken"  ->  1 piece (~100g), 320 cal
logged:   3 x 320                   =   960 cal · 75 g
correct:  3 x 165                   =   495 cal · 41 g
```

## Two faults, and the second is the surprising one

**1. The `50g` was discarded.** The user supplied the single most
decisive fact about the food and nothing downstream could recover it.

⚠️ That gap is a direct consequence of
[81](./81-bug-a-looked-up-portion-described-the-order-not-one-serving.md),
and the right trade: 81 stopped passing the *quantity* to the lookup,
because the model folded it into the portion and double-multiplied. But
that left `food_name` as the **only** channel a size can travel through —
and nothing told the classifier to put one there.

**2. "boneless" was invented.** The user never said it.
[68](./68-bug-a-compound-dish-was-split-into-its-fillings.md) forbade
*dropping* a qualifier; nothing forbade *adding* one. An invented word
narrows the food to something the person did not describe, and it is then
looked up as though they had.

## The fix

A stated measurement is carried into `food_name` verbatim, with the
reported case as the worked example:

```
"fried chicken around 50g per piece, 3 pieces"
    -> food_name "fried chicken portion (50g) ", quantity "3"
       (NOT "fried chicken" x3 -- a 100g piece is DOUBLE a 50g one,
        and nothing later knows which was eaten)
"8oz steak"  ->  "steak (8oz)"
```

…and inventing a qualifier is forbidden outright.

Verified live, stable 3/3: `'fried chicken portion (50g) ' x3`, and the
confirmation now reads *"per 1 fried chicken portion (50g) "* — ticket 82's
rule making the assumption reviewable before the ✅.

⚠️ **The invented name persisted until its food row was retired.** The
classifier kept answering `boneless fried chicken` because `#37` was in
the known-foods list — the same poisoning ticket 81 hit with `cookie`.
Worth restating as a standing rule: **a wrong food row keeps producing
the wrong answer long after the prompt is fixed, so retiring it is part
of the fix, not cleanup afterwards.**

## Live data

- `#37 boneless fried chicken` retired.
- Entries 470/471 voided; re-logged at **495 cal / 41 g**.
- Today: 1621 cal / 131 g.

## Verified — mutation-proven

| Mutation | Caught by |
|---|---|
| Remove the measurement rule (the original bug) | 6 failures |
| Remove the no-invention rule | 1 failure |
| Clip an *older* rule while editing the block | 1 failure |

⚠️ The third guards the real hazard of this file: four qualifier rules now
sit in one block, and a prompt edit is exactly where an older instruction
gets silently clipped. Four tests assert the earlier ones still stand.

- 3123 Python tests pass (11 new), ruff clean.
