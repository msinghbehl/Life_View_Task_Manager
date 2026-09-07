# 53 — UI: say which gauges are limits, and fold away the horizons you are not acting on

Status: shipped 2026-09-07
Reported by: the user, first day of real use

> *"coffee and calories are not floors but ceilings since I am trying to
> limit them"*

> *"i think it might make sense to build a separate tab or page for weekly
> items and monthly items since the today page is too busy now"*

## D1 — the config was already right; the UI never said so

Checked before changing anything:

```
Calories   cap    day   2500 CALORIES
Coffee     cap    day   3 COUNT
Brushing   floor  day   2 COUNT
Fluids     floor  day   100 FLUID_OUNCES
Fruit servings   floor  day   3 COUNT
Protein    floor  day   150 GRAMS
```

Nothing was misconfigured. But a Cap and a Floor rendered **identically**
— the same amber bar filling left to right, the same number beside it —
so nothing on the row said whether you were spending toward a limit or
building toward a target. The only signal was a colour that appears at
the extremes (`--bad` on breach, `--good` on met), which tells you
nothing for the whole middle of the day.

Concluding your calorie Cap had been set up as a Floor was a reasonable
reading of what the screen showed. Each row now carries `max` or `min`
under its period.

⚠️ Worth noting for the next person: the ratio label
`0/4 floors met` was *also* correct and *also* unclear, and had already
been widened once for the same reason (ticket 52 D2). Two separate
symptoms of one gap — the page knew about direction and never mentioned
it.

## D2 — folded, not moved to a fourth tab

`Today` reached ~32 rows once week and month joined it. Only the **day**
group is open on load; the others keep their headings and counters
(`THIS WEEK 0/6 done`) and expand on tap.

⚠️ **A fourth bottom-bar tab was the obvious alternative and is
deliberately refused.**
[LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md) fixes the
bar at three slots — `Today · Growth · Areas` — and splits them by
*purpose*: `Today` acts, `Growth` reviews. A weekly Allowance is not a
review surface. Its current period is live right now and you log against
it today, which is `Today`'s own job; putting it on its own tab would
split one question ("what do I owe") across two places by an axis that
is not purpose.

⚠️ It is also **not** a range control, which LVTM-0020 refuses outright
for this page. Every figure here stays `window=today`; the cadence groups
are the same live numbers, folded.

If the collapse turns out not to be enough, the honest next step is an
ADR amendment arguing the three-slot decision — not a fourth tab added
quietly against it. Flagged for the user rather than decided unilaterally.
