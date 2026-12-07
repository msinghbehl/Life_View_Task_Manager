# LVTM-0012 — XP is windowed growth from a baseline; the Level is the only high-water mark

> ⚠️ **Amended by [LVTM-0040](./0040-every-record-is-the-truth-of-the-log.md) (2026-11-30): the Level is a fold of the log read fresh, so it can fall when the log changes to say an earn never happened; it still never falls from a loss.**

Decided 2026-08-29 in
[09 — Progression system](../../updates/shipped/09-progression-xp-levels.md)
(D1/D2/D3/D4/D11). Applies
[LVTM-0011](./0011-measured-goals-fold-a-reading-log.md)'s `start_value` idea
to the whole profile, and **amends 01 D13's presentation** — its structure is
untouched.

**There is no lifetime XP total anywhere in the UI. Every figure carries a
`since` date. The Level is the sole exception, and it can never fall.**

⚠️ **Amended 2026-08-30 by
[LVTM-0027](./0027-high-water-marks-are-stored-folds-are-not.md): never falls
*except on a Correction*.** Once
[LVTM-0026](./0026-the-economy-is-a-fold-not-a-ledger.md) made XP a fold,
`Σ Δ>0` became something a repair can lower — so the peak is **stored** as
`xp_high_water` (the XP, not the integer level, so `A` stays tunable). It is
**held on a Backfill** and **re-folds on a Correction**, which is
[LVTM-0025](./0025-a-correction-differs-a-backfill-completes.md)'s rule for
`best_streak` applied unchanged. This ADR's two stated threats — inactivity
and losses — are still fully defended; a Correction is a third thing, a claim
that the past was fictional.

```
growth(a, b)  =  Σ xp_delta  WHERE ts BETWEEN a AND b      -- the headline
lost(a, b)    =  Σ xp_delta  WHERE xp_delta < 0 AND ts BETWEEN a AND b
level         =  min(100, ⌊√( Σ xp_delta WHERE xp_delta > 0 ) / A ⌋)

default window  30 days;  6mo / 1yr / all-time are other picks
all-time is not a concept — it is the window whose baseline is row one
```

## Why a cumulative total had to go

The ticket named the risk it was built to survive: *"in a single-user tool
with no leaderboard and no external audience, an invented score can become
noise you learn to ignore."* That risk is not vague, and it has a precise
cause: **a counter that only ever goes up carries no information after the
first month.** Watching `18,240` become `18,285` tells you nothing you did
not already know.

What replaces it came from the question actually being asked — *"how far have
I come from that time"* — which is a **comparison between two points**, not a
counter. The Ledger is append-only and timestamped (01 D13), so this is the
same fold with different bounds. A `WHERE` clause, and nothing new stored.

This is the shape LVTM-0011 already found one level down: a measured Goal
needed a **`start_value`** so progress ran from a baseline instead of from
zero. Here the baseline is user-chosen and movable, but the idea is
identical — **growth is meaningless without a stated origin.**

## What windowing dissolved

Two of the ticket's open questions stopped existing rather than being
answered:

| Question | Why it is gone |
|---|---|
| *"Does XP decay?"* | Decay existed to keep the number honest about **current** momentum. A window *is* that. A lazy month shows as a smaller window rather than as XP confiscated — so the ticket's own objection, that *"decay punishes holidays, which the Habit `Paused` state deliberately does not"*, never has to be traded off. |
| *"Can levels be lost?"* | A high-water mark cannot fall by construction. No demotion rule needed, and none of its discouragement bought. |

## The Level is `Best`, for XP

[CONTEXT.md](../../CONTEXT.md) defines **Best** as *"the highest streak a
Habit or Allowance has ever reached. Kept forever, so losing a streak never
erases having achieved it."* The Level is exactly that for the economy —
which is what makes it repo-native rather than an imported game mechanic.

It folds **positive deltas only**, so monotonicity needs no special rule and
survives the existence of losses
([LVTM-0014](./0014-structure-punishes-the-economy-rewards.md)). You did do
the work in March; a bad August does not undo it.

**Coarseness is the point, not a compromise.** The Level moves a handful of
times a year, so each move is an event — the same underlying number as the
rejected counter, and the compression is the entire difference. Daily
encouragement was never its job: D2's windowed figure moves every day, which
is precisely what frees the Level to be slow.

## The curve is a plateau detector

Cumulative XP for level *n* is `A·n²` (A = 25), capped at 100 levels. The
framing is **progressive overload** — a fitness principle, not a game one:
maintaining the same stimulus stops producing adaptation.

That gives the curve a job **nothing else in the system does**. Every other
number rewards output. This one detects when output has *stopped growing*:
the windowed figure reads a steady 13,000/year as fine forever, while the
curve reads it as a plateau and says so by visibly slowing. Cost per level
grows as `A·(2n−1)`, so a level in year ten costs roughly five times one in
year one, and L100 is reachable in ~19 years at flat output but far sooner if
output actually grows.

Rejected **linear** (levels stay comparable across years, but nothing then
expresses overload — and D2's window already supplies comparability, so the
Level did not need to); **pure exponential** (L8 at ~255,000 is decades out —
the freeze problem merely deferred); and **piecewise tiers** (level 21
abruptly costs 4× level 20, a cliff felt on the day it is crossed, at a seam
nothing in the domain picks).

## For the next engineer

- **Never render an unbounded lifetime XP total**, not even in a debug view
  that ships. It is the one artifact this ADR exists to prevent, and it will
  reappear the first time someone wants "a single impressive number."
- **The Level is global and single-number, and so is the economy.** 01 D13's
  scope rule is untouched: windowing changes the fold's *bounds*, per-Area
  breakdowns partition its *output*. **There are no per-Area levels and no
  per-Area economies.** If a change wants one, it is reopening 01 D13, not
  extending this.
- **`A` and the window defaults are tunable; the absence of a lifetime total
  is not.** Retuning `A` moves everyone's level, which is acceptable only
  because the Level is presentation over a fold — but it means `A` should
  change approximately never once real history exists.
- **Baselines are user-chosen, so a baseline before the first Ledger row is
  legal and must render as all-time**, not as an error or an empty state.
- At cutover the Ledger starts **empty**, and backfilling it would be wrong —
  it would price history at today's rates, which
  [LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)
  exists to prevent. The baseline this economy measures from is day one of
  the new system, which is exactly what was asked for.
- This ADR completes a family with
  [LVTM-0006](./0006-nothing-derived-is-stored.md) and
  [LVTM-0011](./0011-measured-goals-fold-a-reading-log.md): 0006 replaced
  stored period state with a fold, 0011 replaced the last stored derived
  value with a fold, and this replaces the stored-feeling *lifetime total*
  with a fold whose bounds you choose. If a future change stores a running
  total, reread all three.
