# 95 — Bug: a size word on the unit was dropped

Status: **shipped**
Found while logging for the user, 2026-09-20

> *"3 small to medium sized slices of chili chicken bread toast"*

classified as `'chili chicken bread toast' x3`. The size went missing, so
the lookup assumed a large slice — **80 g of chicken, 320 cal each**.

## ⚠️ Two earlier rules should have covered this and neither did

- **81** requires size words to be kept, but every example puts the size
  on the **food**: "small cookie", "large latte". Here it sits on the
  **unit** — "small *slices*" — and there the model reads it as packaging
  and discards it.
- **93** requires a stated **measurement** to be carried ("8oz",
  "50 g per piece"). "Small to medium" is a judgement, not a number.

Reproduced 2/2 on `3 small slices of garlic bread`, which matches no food
row — so it was the rule, not a poisoned table.

## The fix

A size attached to the unit is carried too, with the reason attached
(*it is dropped because it reads like packaging*) and the reported case as
the worked example. Verified live: `'small slice of garlic bread' x3`,
and `2 eggs and a banana` is untouched.

## ⚠️ The confirmation then caught a second error, which is the point

With the size carried, the lookup returned a portion that **stated its own
contradiction**:

```
"1 slice chili chicken bread toast (~90g, estimated as 2 slices white
 bread + 40g cooked chicken + 1 tbsp chili sauce + 0.5 tbsp butter)"
```

One slice of toast cannot contain **two slices of bread**. Ticket 82
required a portion to state the assumption its numbers rest on, and that
is exactly what made this visible — before the ✅, in one line.

Corrected against the model's **own** component list rather than
re-estimated: removing the duplicated slice (~75 cal, 2.5 g) gives
**245 cal / 11.5 g** per slice, 735 for three.

⚠️ That is arithmetic on an estimate, not a measurement. Flagged to the
user as the one number still worth checking against reality.

## Live data

- Entry logged against **2026-09-19**, the day it was eaten (backdated;
  an Entry is an append-only log row, so logging it late changes nothing
  about what kind of write it is).
- The poisoned `#39` row from the first attempt was retired before
  re-logging — ticket 93's standing rule: a wrong food row keeps
  producing the wrong answer long after the prompt is fixed.

⚠️ **Logging it honestly broke a streak.** 2026-09-19 reaches
**2668 cal against a 2500 cap**, so Calories closes `failed` and its
streak resets to 0. That is the fold working: the day was over budget, and
the number only ever looked fine because the meal was missing. Reported
rather than quietly left for the user to find.

## Verified — mutation-proven

| Mutation | Caught by |
|---|---|
| Remove the unit-size rule (the original bug) | 4 failures |
| Clip an *older* rule while editing the block | 1 failure |

⚠️ **Five qualifier rules now share one block.** 93 added the
clipped-an-older-rule guard for four of them; this is the fifth. That
guard is the one most likely to earn its keep, because the failure it
catches is invisible in a diff review.

- 3161 Python tests pass (11 new), ruff clean.
