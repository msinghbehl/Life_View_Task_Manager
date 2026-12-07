# 34 — Spec: a food table, so "I ate two eggs" logs itself

Status: ready-for-agent

## The problem

Logging food today means doing arithmetic in your head: *"two eggs and a
banana"* → 261 calories, 13g protein → two Entries, typed by hand. That
friction is why calorie tracking dies in week two. The bot should resolve
the food to its numbers and propose the Entries.

Both targets now exist: `Calories` (cap, 2500/day, CALORIES) and
`Protein` (floor, 150/day, GRAMS), both Fitness, both from 2026-09-07.

## D1 — `food` is reference data, and it is NOT versioned

⚠️ Apply [LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)'s
test: does `mark(day) = satisfied ÷ required` read the food table? **No.**
It reads the *Entry's* amount. The food row is consulted once, at write
time, to compute that amount.

So the food table gets **no version side-table**, and — the part that
matters — **the Entry stores the resolved amount, never a food_id the
fold would dereference later**. Correcting "banana = 105, not 121" must
leave yesterday's Entries at 121. A food row is what you *believed* when
you logged; the Entry is what you logged. Storing a reference instead of
a number would make a typo fix silently rewrite history, which is exactly
what LVTM-0024 exists to prevent.

A `food_id` column on `entry` is therefore **refused**. If provenance is
wanted, it belongs in the Entry's existing `note`.

## D2 — One food yields up to two Entries, one per unit

An Entry carries **one amount and one unit** (it may name several
Allowances, but not several units). Calories and protein are different
units, so each food logs as two Entries.

⚠️ Resolve each unit against the *live* Allowances independently. If only
`Calories` exists, write the calorie Entry and **skip protein silently** —
that is not a partial failure, it is "protein isn't tracked here." Never
write an Entry against zero Allowances (04 D2), and never fail the whole
capture because one of the two has nowhere to go.

## D3 — Round ONCE, at the end

⚠️ The subtle bug this decision exists to prevent: storing per-unit
protein already rounded to whole GRAMS, then multiplying. A banana is
1.48g; rounded per-unit it is 1g, so three bananas read 3g instead of 4g,
and the error compounds with every multi-item meal.

⚠️ **Round half UP, not with Python's `round()`.** `round()` is
banker's rounding (half-to-even): it sends `2.5g → 2` and, worse,
`0.5g → 0`, so a food with half a gram of protein logs as zero and a
recurring `x.5` silently under-counts every single day. Use explicit
half-up on the exact `Fraction` — e.g. `(value + Fraction(1, 2)).__floor__()`
— never the builtin. This is a rounding *mode* bug, not a precision bug:
it survives all the exact-arithmetic care D3 otherwise demands.

Store per-unit values at **higher precision than the Entry's unit** —
`calories INTEGER` (whole calories) and `protein_mg INTEGER`
(milligrams) — multiply by quantity **exactly**, using `fractions.Fraction`
as the rest of this codebase does, and round to the Entry's unit scale
exactly once, last. `Unit.GRAMS` has 0 decimals
([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)), so the
Entry still stores a clean scaled integer — the extra precision lives only
in the reference table, never in an amount.

## D4 — An unknown food is proposed, never written on the model's say-so

Matching a known food writes through the existing path. An **unknown**
food triggers one lookup, and its result is **always** shown for
confirmation before anything lands — the numbers, the assumed portion,
and where they came from:

```
🍽 "I ate a chicken burrito"

Burrito, chicken (1 burrito) — not in your food table.
  Looked up: 650 cal, 30 g protein
  Log it, and remember it for next time?
        [ ✅ Yes ]   [ ❌ No ]
```

On ✅: write the Entries **and** insert the food row, so it is never
looked up again. On ❌: write nothing and store nothing.

⚠️ This is [LVTM-0029](../../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)'s
shape reused, and the reasoning transfers exactly: a wrong number here is
not a wrong receipt, it is a corrupted **fold** — `Remaining`, Breach,
streak, XP and the heatmap all recompute from it, and 650-vs-900 for a
burrito looks equally plausible on every one of them. The gate is the
only thing standing between a confident bad guess and five wrong numbers.

⚠️ A *known* food still confirms when it arrives by voice
([33](../shipped/33-confirm-every-voice-write.md)) — that rule is
unchanged and not re-litigated here.

## D5 — The lookup reuses the existing OpenRouter call site

No new dependency, no scraper, no nutrition API key. `bot.py` is already
the only process that calls OpenRouter (03 D9, and the `/retry` 501
precedent in [LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md)).
The lookup is **one extra call, only for a food not in the table** — a
cost that trends to zero as the table fills, which is the entire point of
caching on ✅.

The prompt must ask for a **named portion** ("1 medium banana", "100g
cooked") and return it alongside the numbers, because "chicken breast"
without a portion is the single largest source of wrong nutrition data.
Display that portion in the confirmation — it is what the user is
actually checking.

## D6 — Matching is loose, and the gate is what makes that safe

Match on name, case-insensitive, plus an `aliases` column ("ON protein",
"whey scoop"). ⚠️ This is deliberately noisy, exactly like `core/sweep.py`'s
label-substring matching — and it is safe for the same reason: **nothing
is written without an explicit confirmation**. Do not add a fuzzy-scoring
threshold to tune; if a match is ambiguous, ask which one, the way an
Entry naming no Allowance already asks.

## Seed data

Supplied by the user, loaded from the scratchpad — ⚠️ this is personal
data and **must not enter the repo**: no food names, brands or figures in
any tracked file, this spec included.

⚠️ Where a supplied name is misspelled, store the **correct** spelling and
keep the misspelling as an alias. The misspelling is what the user
actually types, so dropping it costs a match on every future capture.

## Validation gate

- [ ] `food` table exists with per-unit `calories` and `protein_mg`, a
      portion description, and aliases. Soft-delete only (LVTM-0002).
- [ ] "I ate 2 eggs" resolves to 140 cal / 12 g and writes **two** Entries
      against the right Allowances.
- [ ] ⚠️ Three bananas log **4 g** protein, not 3 — proving D3's
      round-once, with a test that fails under round-per-unit.
- [ ] ⚠️ A food with 500 mg protein logs **1 g**, not 0, and 2500 mg logs
      **3 g**, not 2 — proving half-up rather than banker's rounding.
- [ ] Correcting a food row leaves existing Entries untouched — asserted,
      not assumed (D1). ⚠️ The assertion that actually carries this is
      that `entry` has **no `food_id` column**: with no reference to
      dereference, the guarantee is structural. A test that merely edits a
      food and re-reads an unrelated Entry passes even if someone later
      adds the column and the dereference.
- [ ] An unknown food writes nothing before ✅; declining leaves no Entry
      **and no food row**.
- [ ] Confirming an unknown food writes the Entries and caches the food,
      and the next mention performs **no lookup** (assert the model is
      never called).
- [ ] With only `Calories` live, a food still logs calories and skips
      protein without erroring.
- [ ] Full suite green; `ruff` clean; no file over ~300 lines.

---

# Shipped — verified 2026-09-07

Built and in use; the ticket simply was not moved when it landed.
Confirmed complete by the two three-week simulations rather than by
inspection alone:

- **A known food resolves from the table** and multiplies correctly —
  "two eggs and a banana" wrote 140 cal / 12 g and 121 cal / 1 g, and
  "two slices of bread" wrote exactly 2×.
- **An unknown food is looked up, priced, and gated behind ✅** (D4) —
  chicken burrito, peanut butter and salad were each proposed with their
  numbers and only written on confirmation.
- **Two Entries per food, one per unit** (D2), asserted by row count.
- Migration `0021_food.sql` applied; 13 foods live.

Two changes landed on top of this ticket afterwards:
[43](43-ux-one-meal-produces-four-receipts.md) made one food produce one
receipt rather than one per unit (presentation only — the Entry rows are
unchanged), and D3's rounding was already amended during the original
build to `round_half_up`.
