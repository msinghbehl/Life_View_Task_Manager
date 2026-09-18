# 82 — Bug: a portion hid the assumption that decided it

Status: **shipped**
Reported by: the user, 2026-09-17, from real use

> *"For milk tea 12oz it didn't pick the calories and protein right — I
> added water, tea and milk to make this milk tea, I would say milk was
> about 8oz."*

## What was stored

```
#32 'tea with milk'   "1 cup (240ml) tea with milk"   20 cal · 1.0 g
```

⚠️ **That number was not absurd — it was right for a *splash* of milk.**
Nothing in ticket 67's validation could have caught it: 20 cal with 1 g
protein is internally consistent, within every bound, and physically
possible. It was simply a different drink from the one the user made.

The correct figure comes from the user's own table, not a re-estimate:

```
#3 Milk    240 ml = 160 cal · 8.0 g
8 oz ≈ 237 ml ≈ one whole Milk portion
+ tea, water                       ≈ 162 cal · 8 g
```

## ⚠️ The confirmation gate worked, and still did not help

An unknown food is never written on the model's say-so — it is proposed,
and written only on a ✅ that shows the numbers and the portion in full
(04 D4/D5). That gate did its job here. The prompt read:

> `Looked up (per 1 cup (240ml) tea with milk): 20 cal, 1 g protein`

and there is **nothing in that line a person could have caught**. The one
number that decided the answer — how much of it is milk — is the one the
portion never states. *A gate you cannot review is not a gate.*

That is the real defect, and it is a different one from
[81](./81-bug-a-looked-up-portion-described-the-order-not-one-serving.md):
81 was arithmetic (the quantity applied twice, catchable by a rule), this
is **an assumption the reviewer was never shown**.

## The fix

The lookup prompt now requires the portion to state the assumption its
numbers rest on, whenever there is one:

```
BAD  "1 cup (240ml) tea with milk"        -- how much of it is milk?
GOOD "1 x 12 oz milk tea (8 oz milk)"
BAD  "1 bowl of curry"
GOOD "1 bowl chicken curry (~150g chicken, 1/2 cup coconut sauce)"
```

⚠️ **The worked example in the prompt is this exact failure**, not an
invented one. A rule carrying a concrete counter-example is the one that
survives a model swap.

Verified against the live model — and note the third line, which is the
one that shows it has not simply become verbose:

```
tea with milk  → "1 cup (240ml) tea with milk (assumed 1 tbsp/15ml milk)"  27 cal
chicken curry  → "1 bowl chicken curry (~150g chicken thigh, 1.5 cups sauce…)"
banana         → "1 medium banana (118g)"
```

A banana has no assumption to declare and gains no noise. "Assumed 1 tbsp
milk" is exactly what the user needed to see before tapping ✅.

## Live data

- Corrected `#32` to `1 x 12 oz milk tea (8 oz / 240 ml milk, tea, water)`
  — **162 cal, 8 g**, derived from the user's own `Milk` row rather than
  re-estimated.
- Added aliases `milk tea`, `chai`, so the drink resolves however it is
  said. The re-log then hit the table directly with **no lookup call at
  all** — the alias doing its job.
- Voided entries 405/406, re-logged as 413/414 (+ 12 fl oz to Fluids).
- Past Entries elsewhere are untouched; they stored their own resolved
  amounts.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Remove the assumption rule from the prompt | 2 failures |
| Hide the portion from the ✅ confirmation | the assumption-reaches-the-user test |

The second mutation matters most: the rule is worthless unless the portion
text actually travels to the prompt the user reads. One test asserts the
counterfactual directly — with the **old** portion text the confirmation
contains no milk quantity at all, which is precisely why ✅ could not
catch it.

- 3002 Python tests pass (5 new), ruff clean, bot restarted.

## ⚠️ Left for the user, not decided here

Today lands at **2502 of a 2500 cap** — over by 2. Whether that is a real
breach depends entirely on the cookie estimate from ticket 81, which is
still the model's `30 g` guess (a *medium* cookie's weight). If those
cookies were genuinely small, the day is comfortably under. Deliberately
not adjusted: guessing a number downward to clear a cap is exactly the
self-serving edit the economy must never make on its own
([LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)
refuses to price overshoot for the same reason).
