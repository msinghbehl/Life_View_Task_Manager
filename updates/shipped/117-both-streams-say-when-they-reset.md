# 117 — Both streams say when they reset, and the freeze count has an answer

Status: **shipped**
Asked for by: the user, 2026-10-04

> *"We should do the same resets on for the allowances too so that it's
> clear on when these two streams resets on. Also the freeze 5/30 day
> sign ... when does it reset? I think we should reset it each month and
> also have a view on how many times I froze that habit, or allowance
> that month so that I can see a trend."*

## The freeze counter had no answer

It was a **trailing 30 days**, computed as `today - 29 .. today`. It never
reset — it only dropped days off the back as they aged — so "when does
this clear?" was genuinely unanswerable, which is why it got asked.

Now a calendar month. ⚠️ **A reset buys legibility at a price**: eight
freezes on 30 September read as zero on 1 October, and a count that
clears itself is precisely the save-from-slip-up softening ticket 98
refused to build. The price is paid by the **trend** — the confirm step
shows the previous months beside the current one, at the moment of the
decision rather than in a report nobody opens. The slate is never
actually clean while you are choosing.

The trend is real already:

```
Fruit servings   05:0  06:0  07:0  08:0  09:3  10:1
```

⚠️ The history keeps its **empty months**. A trend with the zeroes
stripped out is a list of bad months, not a trend.

## Both streams now name their boundary

116 gave weekly Habit rows `· resets Mon`; gauges had nothing, so the
difference the user originally asked about was still half-invisible.

## ⚠️ One format is wrong for two of the three periods

A first draft rendered a weekday for every Allowance and shipped:

```
Fruit servings · day · resets Mon
```

A daily Allowance resets **every midnight** — naming a weekday says the
opposite of the truth. And `resets Sun` for a monthly one (2026-11-01
happens to be a Sunday) is true and useless. The label is now per period:

```
day     nothing    — it resets at midnight like everything else
week    resets Sun — the weekday IS the fact (Sunday-start, LVTM-0008)
month   resets Nov 1 — the date is the fact
```

Caught by reading the live output after deploying, not by a test.

## ⚠️ A test that passed against working code, then against broken code

The e2e for this failed first against **correct** code: `.gauge-row__per`
is `text-transform: uppercase`, so `innerText` returns `RESETS SUN` and a
case-sensitive `/resets Sun/` missed it.

Fixing the positive assertions left the negative one — `.not.toMatch(
/resets/)` — passing *trivially*, because it could never match uppercase
text whatever the code did. The mutation test is what exposed it:
removing the `day` guard left all three green. `/i` on the negative
assertion, and the mutant then fails exactly one test.

A vacuous negative assertion is the worst kind: it is green on day one
and green on the day it breaks.

## Proof

```
MUTANT monthly count falls back to 30 days   1 failed
MUTANT trend drops its empty months          2 failed
MUTANT gauge stops reporting its reset       2 failed
MUTANT day gauge names a weekday             1 failed  (vacuous until /i)
python                                    3861 passed
e2e chromium + mobile                      315 passed
```
