# 96 — Two coffees, keyed to the dairy not the cup

Status: **shipped**
Asked for by: the user, 2026-09-20

> *"When I am at the office I drink coffee at the office which is mix of
> the 8oz coffee plus half and half milk I add on top, but when I am at
> home I use Darigold milk I got from Costco... I usually do 1 whole
> bottle per coffee cup at home. How do we account for these two separate
> coffee items along with varying quantities of 12oz and 16oz etc?"*

## The question contains a wrong premise, and it is worth naming

The question assumes cup size is the variable to model. It is not.

```
brewed black coffee, 8 fl oz  ->   2 cal   (USDA)
```

Caffeine is free. **Every calorie in a cup of coffee comes from what goes
in it**, so a 12 oz cup and a 16 oz cup of the same drink differ by
1-2 cal — below the noise floor of every other estimate in the food
table. Keying rows to cup size would add rows, add lookup ambiguity, and
buy nothing.

Keyed to the dairy instead, the two drinks turn out to scale in
*opposite* ways — which is the real finding:

| | dairy | scales with cup size? |
|---|---|---|
| Home | 1 whole Darigold bottle, fixed | **no** — 1 bottle is 1 bottle |
| Office | poured to taste | yes, in principle |

Home is size-independent by construction. Office was reported as the same
12 oz cup every time, so it is size-independent *in practice*. Both
collapse to one row each, and no size handling was built.

## The rows

```
#41  Protein milk bottle   1 bottle                         170 cal, 14 g
#42  Caffeine at home           1 mug + 1 whole bottle           173 cal, 14.3 g
#43  Workplace coffee         12 oz cup, 8 oz coffee + ~2.5 oz  100 cal, 2.5 g
```

`#41` is the label, read directly, and stands alone so the bottle is
loggable outside coffee and so `#42`'s arithmetic is auditable against a
source rather than against itself.

## ⚠️ `#43` is an estimate; `#41`/`#42` are a label

The distinction matters for anyone correcting these later.

`#42` is 170 (label) + ~3 (8-11 oz of black coffee). Only the 3 is
estimated, and it cannot be wrong by more than ~2 cal.

`#43` has a genuinely uncertain factor — the pour. The stated pour was
**"around 2-3 oz"**, which is 4-6 tbsp, a range spanning 40 cal:

```
2.0 fl oz half & half (60.4 g) + 8 oz coffee ->  80.5 cal, 2.07 g
2.5 fl oz              (75.5 g)              -> 100.2 cal, 2.51 g   <- stored
3.0 fl oz              (90.6 g)              -> 119.8 cal, 2.96 g
```

The midpoint is stored. The picked option in the clarifying question was
"~1/4 cup", which is exactly 2.0 fl oz — the *bottom* of the written
range — so the free text was taken as the better evidence and the
disagreement is recorded here rather than silently resolved.

Cross-check that stopped this being a bare guess: 8 oz coffee + 2-3 oz
dairy = 10-11 oz in a 12 oz cup, consistent with the reported "don't fill
it full". The geometry and the stated pour agree.

To move it:

```
python3 scripts/foods.py edit 43 --cal 80  --protein 2.1   # 2 oz pour
python3 scripts/foods.py edit 43 --cal 120 --protein 3.0   # 3 oz pour
```

## Lookup

Every natural phrasing resolves to exactly one row; bare `coffee` stays
ambiguous and **asks** rather than guessing, which is correct — it now
genuinely names four different drinks.

```
'office coffee' / 'coffee at office' / 'work coffee'  -> Workplace coffee
'home coffee'   / 'coffee at home'                    -> Caffeine at home
'darigold'      / 'darigold bottle'                   -> Protein milk bottle
'coffee'  -> ASKS (latte, decaf latte, Caffeine at home, Workplace coffee)
```

No `darigold` token appears in `#42`'s name or aliases, deliberately:
`lookup_by_name_or_alias` matches by substring, so reusing the word would
have made `darigold` ambiguous between the bottle and the coffee for no
gain.
