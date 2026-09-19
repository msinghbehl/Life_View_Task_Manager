# 87 — A paused commitment says so on the page

Status: **shipped**
Reported by: the user, 2026-09-18, from real use

> *"I did the command in Telegram to freeze protein and fruit servings,
> but I feel we also need a UI change to show us that protein and fruit
> servings is frozen today."*

The pause had worked exactly as asked:

```
allowance_pause  Protein         2026-09-18 → 2026-09-18
allowance_pause  Fruit servings  2026-09-18 → 2026-09-18
```

…and `Today` said nothing. The rows rendered normally, the bars filled
normally, and the counter still counted them.

## ⚠️ The third time this exact shape has come up

- **80** — a cached `Today` was pixel-identical to a live one.
- **83** — a frozen day was pixel-identical to a normal one.
- **87** — a paused row is pixel-identical to an owed one.

Each time the write is correct and the page is silent about a state that
**changes what the numbers mean**. Worth naming as a pattern rather than
fixing a third instance and moving on: whenever something alters whether a
figure is *owed*, the page has to say so, because "not required" has no
visual of its own — it is an absence, and an absence looks like normality.

## The predicate

`is_paused_on(conn, id, day)` on both `core.allowance_log` and
`core.habit_streak`, each asking `any_pause_covers` over that entity's own
current period.

⚠️ **It asks about the PERIOD, not the day** — because that is what the
fold asks. A one-day pause inside a *weekly* Allowance pauses the whole
week, so reporting "paused today" for the day alone would describe a
different rule from the one actually applied.

⚠️ **A whole-day freeze arrives through the same loader** (ticket 83), so
one rule covers both and they cannot disagree. A frozen day shows every
row as paused, with no extra wiring — asserted by its own test.

⚠️ **An unscheduled weekday is NOT paused.** LVTM-0022 keeps *nothing due*
deliberately distinct from *paused*, and reporting a Saturday as paused
would claim a rest day the user never declared.

⚠️ **It is independent of "met".** A paused period satisfied anyway still
folds to MET ("met wins over paused", LVTM-0024), so a row can be both
full and paused — the bar says what you did, the chip says whether it was
owed. The user's own Protein is exactly this case: paused, and already
over its 150 g floor.

## The row

A `paused` chip, and the row recedes.

⚠️ **A word, not a colour or an icon.** The six heatmap states are encoded
by *shape* precisely because colour alone survives neither a re-skin nor a
colour-blind reader (LVTM-0022/LVTM-0028); a row deserves the same, so the
state is legible as text.

⚠️ **Neither `--bad` nor `--good`.** Setting something aside is a
deliberate act, not a breach and not a win.

⚠️ The recede is `color`, never `opacity`. Fading a compliant token until
it fails AA is the exact mistake ticket 78 found in `.cal__out`.

## ⚠️ And it leaves the counters

`8/11 done`, `4/5 ok` — a paused commitment is **not due**, so it drops
out of both numerator and denominator.

Left in, the counter could never reach its own total on a day the user
deliberately rested: the page would read as permanently unfinished as a
*consequence of resting*, which inverts the whole point. Its own test
pins `1/1 ok` with one of two gauges paused.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Predicate always `False` (the original silence) | 5 failures |
| Predicate always `True` | 3 failures |
| Chip never rendered | 2 failures |
| Paused rows back in the denominator | 1 failure |

- 3062 Python tests pass (10 new), ruff clean, `tsc --noEmit` clean.
- 358 e2e passed, 0 failed, across Chromium/Firefox/WebKit (4 new). No
  snapshot re-baselining needed — the default fixtures have nothing
  paused, so nothing moved.
- Confirmed live over the tailnet against the user's **real** pauses:
  `Protein paused=True`, `Fruit servings paused=True`, everything else
  `False`.

## Also answered

*"Does the Freeze today button freeze everything?"* — **Yes**: every Habit
and Allowance for today, nothing owed and nothing forgone, and anything
logged still earns. **Tasks are not included**; a Task due today stays
due. ⚠️ That exclusion was stated on the bot's confirmation (ticket 85) but
**not** on the web button — which is precisely why the question had to be
asked at all. Fixed here: the banner now names the scope and the Tasks
exclusion, and the button carries it as a tooltip. Two surfaces for one
act must not describe it differently.
