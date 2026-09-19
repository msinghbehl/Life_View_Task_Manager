# 91 — Bug: a portion that was a count, not a serving

Status: **shipped**
Reported by: the user, 2026-09-19, from real use

> *"I sent a command for egg whites 5 in Telegram and I think it
> multiplied it by 5 twice. Also the multigrain bread calories seems sus
> for 3 slices."*

## The egg whites

```
food  'Egg Whites'   portion "5"    125 cal · 25 g    ← the figures for FIVE
entry 5 x Egg Whites                625 cal · 125 g   ← five logged as twenty-five
```

125 g of protein from five egg whites. The quantity multiplied a portion
that already was five.

## ⚠️ Ticket 81 looked at this exact row and waved it through

81's audit asked *"does the portion lead with a number other than 1?"*,
found five hits, and excused every one as a mass or volume:

```
#3  Milk                        240 ml
#6  Chobani Greek Yogurt        150 g
#7  Just Bare Chicken Breast    114 g
#10 MSFT Grilled Chicken Breast  86 g
#16 Egg Whites                   5      ← not like the others
```

The distinction it missed: **a mass or volume *is* one serving** ("one
240 ml serving"), while **a bare number is a count *of* servings**. Four
of those five were fine; the fifth was the defect, and it was reasoned
away in the same sentence as the four.

⚠️ 81's other defence could not have helped either: its
`_portion_restates_quantity` backstop runs at **lookup** time, for foods
being learned. `Egg Whites` predates it and was never looked up again.

## The fix

A portion that is **nothing but a number** is refused:

```
portion '5' is a bare count, not a serving -- it names how MANY, and the
logged quantity already does that, so the numbers would be multiplied
twice. Describe one unit instead, e.g. "1 egg white (33g)" or "5 egg
whites (165g)" with the figures for that.
```

⚠️ **Narrow on purpose.** Every legitimate portion in the table survives
it, because each names what *one of it* is — including `5 egg whites
(165g)`, which is a named serving of five that a quantity then multiplies
honestly. A rule of "must not start with a number" fails 14 tests.

⚠️ **Enforced in `core`, not a route.** The food table is written from
three places — the classifier's lookup, `scripts/foods.py`, and a CSV
import — so a guard on one of them guards nothing.

## Live data

- `#16` corrected: portion `5` → `1 egg white`, 125 → 25 cal, 25 → 5 g.
  ⚠️ Derived from the row's **own** stored figures (÷5), not re-estimated
  — re-guessing the numbers while fixing the structure would hide whether
  the structural fix worked.
- Entries 456/457 voided; re-logged through the real bot path at
  **125 cal / 25 g**, exactly 5× less.
- Every remaining food row audited under the corrected rule: **one hit,
  now fixed**, and the four mass/volume portions correctly pass.

## The multigrain bread — not the same bug

```
#14  "1 slice multigrain bread (28g)"  80 cal · 4 g
     3 slices = 240 cal · 12 g          ← arithmetic is correct
```

One slice per unit, multiplied once. But the stored figure is **2.86
cal/g**, where multigrain bread runs 2.4–2.7 — so a 28 g slice is nearer
67–76 cal, and three nearer 210 than 240.

⚠️ Deliberately **not** silently adjusted. It is an estimate that may
simply not match the user's loaf, and the label is the authority — the
same conclusion ticket 81 reached for the cookies, where the box settled
it in one move. Left for the user with the exact command.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Drop the guard (the original bug) | 4 failures |
| Reject any portion starting with a number | 14 failures |
| Guard `create_food` but not `edit_food` | 1 failure |

⚠️ One test writes the bad row with raw SQL on purpose — the guard now
refuses to create it through `core` at all, which is the point, so
pinning the *size* of the old bug (625 from 125) needs to bypass it.

- 3112 Python tests pass (22 new), ruff clean.
