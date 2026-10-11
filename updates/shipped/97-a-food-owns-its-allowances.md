# 97 — A food owns its Allowances

Status: **shipped**
Asked for by: the user, 2026-09-20

> *"When I added the egg whites earlier it also for some reason picked up
> brushing and changed its count, also when I add coffee it doesn't
> sometimes pick up coffee log for the allowances of no more than 3
> coffee."*

Two reports. **One defect.**

## The cause

`write_food_entries` resolves CALORIES and GRAMS from the *unit alone* —
every live Allowance measured in calories gets the calories. That works
because the unit identifies the Allowance.

It does not work for COUNT. `Caffeine` (cap 3/day) and `Teeth` (floor
2/day) are both COUNT/day, and nothing about the number 5 says which one
a plate of egg whites belongs to. A food row carried nutrition and
nothing else, so there was **no fact to read** — and the decision fell to
the classifier, per message, unanchored.

Measured against the live database, four trials each:

```
"5 egg whites"               -> invented ENTRY 5 COUNT -> Teeth  2/4
"office coffee"              -> omitted  ENTRY 1 COUNT -> Caffeine    4/4
"had a coffee at the office" -> omitted  ENTRY 1 COUNT -> Caffeine    3/4
```

Entry #488 (`5 COUNT -> Teeth`, source `bot`, no note) drove the
Teeth floor to **−3** on 2026-09-20. Voided as a Correction
(LVTM-0025); `remaining` went −3 → 2.

## The fix

**The decision moves out of the prompt and onto the food row.** CLAUDE.md
already says it: a rule stated in a prompt is a request, a rule stated in
code is a rule.

`food_allowance` (migration `0024`) — `(food_id, allowance_id,
units_per_portion)`, scaled integer, multiplied by the logged quantity
with exact `Fraction` arithmetic and rounded half-up exactly once, the
same as `resolve_food_to_entries`.

⚠️ **Deliberately not versioned.** LVTM-0024's test — *does
`mark(day) = satisfied / required` read it?* — is negative. Like
`food.calories` this is a write-time lookup; the resolved amount lands on
the Entry, which is the log. Re-linking changes future writes and
rewrites no closed verdict.

⚠️ **CALORIES and GRAMS are refused** (`core/food_allowances.py`, not the
migration, so the refusal reaches the user as words): those two are
already resolved from the unit, so a link would write the amount twice.

## The other half: an echo is never written

Once the food row owns its links, any model-emitted COUNT Entry that
merely repeats a food's quantity is either a duplicate of what the link
already wrote, or an invention. `bot_ops/food_entry_guard.py` splits them
by whether the food actually declares the link:

| case | ruling | why |
|---|---|---|
| **linked** | drop silently | the link already wrote it; a second Entry double-counts and there is nothing to ask |
| **not linked** | a **Question**, never a write | the Teeth case — a refusal teaches, a wrong silent write asserts |

⚠️ **Why not simply delete every echo.** "2 fruits" could legitimately be
a food op *and* a real `Fruit portions` count. A blanket drop would trade
a wrong write for a wrong **omission**, which is worse because nothing
announces it. Pinned by four tests under `TestWhatMustSurvive` — a
different amount, an Entry carrying a note, a batch with no food, and an
unresolved Entry that `_execute_entry` still needs to ask about.

## Proof

Both halves mutation-tested; each mutant fails exactly its own tests and
nothing else:

```
MUTANT _write_linked_entries -> []     2 failed (TestTheOmission)
MUTANT guard passes everything through 3 failed (TestTheInvention)
restored                               16 passed
full suite                           3177 passed
```

Re-measured against the live classifier after the change:

```
"5 egg whites"                0/4 Teeth inventions   (was 2/4)
"office coffee"               link writes Caffeine 4/4    (was 0/4)
"had a coffee at the office"  model still echoes 4/4 -> guard drops it
```

⚠️ That last row is the case that justifies the two-tier guard. The model
now emits a *correct* Caffeine entry — which, after the link, is a
duplicate. Without the guard this ticket would have replaced an
undercount with a double count.

End to end, one message now writes three Entries and leaves Teeth
alone:

```
✅ Entry #500 100 CALORIES → Calories    Calories  1371 left
✅ Entry #501   3 GRAMS    → Protein     Protein     63 left
✅ Entry #502   1 COUNT    → Caffeine      Caffeine       2 left
```

## Links seeded

```
#42 Caffeine at home   -> #12 Caffeine, 1 per portion
#43 Workplace coffee -> #12 Caffeine, 1 per portion
```

Managed with `scripts/foods.py link|unlink|links`.
