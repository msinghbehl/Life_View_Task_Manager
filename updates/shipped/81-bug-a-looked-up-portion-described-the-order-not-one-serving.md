# 81 — Bug: a looked-up portion described the order, not one serving

Status: **shipped**
Reported by: the user, 2026-09-17, from real use

> *"I had just sent a Telegram voice note saying small simple cookies 4
> and I think it multiplied it by 4 twice, and I don't think it's the
> right calories and protein for 4 small plain cookies."*

Both halves of that were right.

## What was stored

```
food  #33 'cookie'   portion "4 medium chocolate chip cookies"   560 cal
entry #408           4 x cookie                                 2240 cal
```

`560 × 4 = 2240` — **four small cookies logged as 2,240 calories**, 89% of
a 2,500 daily cap.

## Root cause: the lookup was told the quantity

`_build_lookup_prompt` ended with:

```
Food: 'cookie'. The user is logging a quantity of 4 of it.
```

So the model reasonably sized its portion to the whole order, and
`write_food_entries` then multiplied by the quantity a second time.

Reproduced directly against the live model, which is what settles it:

```
quantity=4 → {"portion": "4 medium chocolate chip cookies", "calories": 560}
quantity=1 → {"portion": "1 medium chocolate chip cookie (~40g)", "calories": 180}
```

⚠️ **It cut both ways, and the under-count was the quieter one.** `butter
chicken biryani` came back as *"0.75 of a restaurant serving"* at quantity
0.75, so the fraction was applied twice (`484` where `645` was meant) —
and that food row then permanently *meant* three-quarters of a serving,
so logging one whole serving on 2026-09-14 recorded 0.75 of one. An
over-count gets noticed; an under-count just quietly flatters the day.

## The fix

**The quantity no longer reaches the model at all.** The lookup's only
question is *"what is ONE of this?"*; scaling belongs to the caller, and
it cannot happen twice if the model never learns the number. The
parameter is gone from the signature, which is what a test now asserts —
an added-back parameter is exactly how this would return.

**Plus an arithmetic backstop**, in the spirit of ticket 67's validation:
a portion whose leading count equals the requested quantity is rejected
and re-asked. A prompt is one model swap away from behaving differently,
and this failure is silent — 2240 calories looked like an ordinary entry.

⚠️ **Compared against the requested quantity, never "does it start with
1".** Five existing foods lead with another number — `240 ml`, `150 g`,
`114 g`, `86 g`, `5` egg whites — and a start-with-1 rule would reject
every one of them. Pinned by its own test.

⚠️ **Re-asked, never silently rescaled.** The portion text is what gets
stored and shown on the ✅ prompt, so dividing the numbers under a portion
still reading "4 medium cookies" would be a different lie — and the food
row would carry that wrong identity into every future log.

## The second fault: the qualifiers were dropped

The classifier turned *"small simple cookies"* into `cookie`, and the
lookup duly estimated a **medium chocolate-chip** one. Ticket 68's rule
("never drop a qualifier to reach a generic name") was framed around
**brands** — "nurri protein shake" is not "protein shake" — and size and
style words were falling outside it, though they are most of the calorie
difference between a small plain cookie and a large chocolate-chip one.

Extended, and verified: *"a large latte"* now keeps `large`.

⚠️ `small simple cookies 4` still resolved to `cookie` until food #33 was
retired — the bad row was in the known-foods list, so the classifier
matched it. **A wrong food row poisons every later capture of that food**,
which is a good reason to retire one rather than leave it.

## Live data

- Voided entries 408/409 (2240 cal), retired food #33.
- Re-logged through the real bot path: *"per 1 small simple cookie (30g):
  140 cal, 2 g"* → **560 cal for 4**. The arithmetic is now right.
- Corrected food #21 `butter chicken biryani` to a full serving
  (860 cal / 24 g, derived as `645 ÷ 0.75` from its own earlier estimate,
  not re-invented). ⚠️ Past Entries are deliberately untouched — they
  stored their own resolved amounts, and only the user knows how much was
  actually eaten on 09-10 and 09-14.
- Audited every remaining food row: no other portion embeds a count.

⚠️ **Still worth the user's judgement:** 30 g is a *medium* cookie's
weight, so 140 cal/cookie may still be high for genuinely small ones.
The 4× error is definitively fixed; the per-cookie estimate is a
judgement call only the person eating them can settle —
`python scripts/foods.py edit 34 --cal <n> --protein <g> --portion "..."`.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Put the quantity back in the prompt | the signature test |
| Disable the backstop | 3 failures |
| Flag anything not starting with 1 | the mass/volume-portion test |

- 2997 Python tests pass (11 new), ruff clean.
- Classifier and lookup both re-verified against the live model.
- Bot restarted.
