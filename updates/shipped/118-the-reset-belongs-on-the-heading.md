# 118 — The reset belongs on the heading, not on every row

Status: **shipped**
Asked for by: the user, 2026-10-04

> *"It's not quite readable."* — with a screenshot showing
> `· RESETS NOV 1FREEZE`.

117 put the reset label on each gauge row. That was the wrong place and
the screenshot showed exactly how wrong:

```
WEEK
· RESETS SUN FREEZE      <- overflowing into the button beside it
max                      <- the direction orphaned onto a third line
```

## Why it broke

`.gauge-row__per` is **34px wide**, `flex-direction: column`, uppercase —
built to hold exactly two tiny stacked tokens, `WEEK` over `max`. 117 put
a third in it. `RESETS NOV 1` cannot fit in 34px, so it overflowed
horizontally and ran straight into the FREEZE control with no gap.

⚠️ The mobile suite did not catch it because it asserts **geometry
against the viewport** (ticket 115) and nothing here left the viewport —
the row was unreadable, not overflowing. A layout test proves the page
fits; it cannot prove the page can be read. The screenshot did that.

## The fix

Every Allowance in a period group shares **one fixed calendar boundary**
(LVTM-0008), so the row was repeating one fact N times in the narrowest
cell on the page. Said once on the group heading instead, where there is
room:

```
ALLOWANCES · RESETS SUN                    3/3 OK
ALLOWANCES · RESETS NOV 1                  0/5 OK
HABITS · RESETS MON                      5/6 DONE
```

⚠️ **Habits are not quite the same case, and the difference is kept.** An
n-per-week Habit anchors to its own `start_date`, so two really can reset
on different days. The heading speaks only when they **all agree** — the
normal case, and true of all six here. The moment any diverges the
heading goes silent and each row carries its own, because a heading that
spoke for all of them would then be lying about some.

Six identical `· resets Mon` suffixes were themselves part of the
unreadability the screenshot showed.

## Proof

```
MUTANT heading stops naming the reset            2 failed
MUTANT day group names a weekday                 1 failed
MUTANT heading speaks when habits disagree       1 failed
python                                        3861 passed
e2e chromium + mobile                          317 passed
```

Verified by screenshotting the running app at 390px, not only by the
suite — which is what found the defect in the first place.
