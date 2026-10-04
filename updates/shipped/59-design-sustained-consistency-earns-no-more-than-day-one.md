# 59 — Design: sustained consistency earns no more than day one

Status: ✅ **SHIPPED 2026-10-03** — `235334f`

> Consistency re-prices the unit inside `price`, on both branches. `PricedEvent.xp` is now a `Fraction` with `round_xp` as the single rounding boundary. ⚠️ Broke two things outside its own file set, because `Fraction` is not bindable by sqlite3: `core/sweep.py` (a real failing test) and `notifier_ops/period_close.py` (latent). Both fixed.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **ready-for-agent** — designed 2026-09-19, not yet built
Raised by: the user
Decision: [LVTM-0030](../../docs/adr/0030-consistency-re-prices-the-unit.md)

> *"for every day that I complete the full today — allowances and habits
> and tasks — I should earn more XP for those same items than the day
> before, since it gets harder and harder to continue... this allows the
> philosophy of improving 1% every day"*

## The gap (unchanged, and real)

`core.economy_price.price` is a flat `rate × weight` lookup. **Day 1 and
day 300 of the same Habit pay the same 5 XP.** A 40-day run is 200 XP —
identical to forty scattered days, which is plainly a different
achievement. The only consistency-aware pricing is four milestone jumps
and a break penalty, both discrete; nothing escalates continuously.

## What was decided

A **Consistency** factor of `min((101/100)^s, 2)`, where `s` is the
streak *entered*, applied **inside `price`** on both the realized and
Forgone branches. Full reasoning, alternatives and rejected shapes are in
[LVTM-0030](../../docs/adr/0030-consistency-re-prices-the-unit.md); the
nine decisions in short:

| # | Question | Decision |
|---|---|---|
| 1 | Bonus on top, or re-price the unit? | **Re-price**, inside `price`, both branches |
| 2 | Per-commitment streak, or run of complete days? | **Per-commitment streak** |
| 3 | Curve and cap | `min(1.01^s, 2)` — cap reached at s=70 |
| 4 | Do milestone bonus / break loss scale? | **Yes**, automatically, no new term |
| 5 | Integer granularity | `PricedEvent.xp` becomes `Fraction`; round once per figure |
| 6 | Versioned, or fixed? | **Fixed constants**, beside `MILESTONE_SHARE` |
| 7 | Which entity kinds? | **Habits + Allowances only**; Goals/Tasks ×1.0 |
| 8 | Where is it visible? | **Completion receipt only** |
| 9 | What is it called? | **Consistency** — "multiplier" collides with `Weight` |

## What the ticket got wrong, for the record

- **The perfect-day bonus does not pass LVTM-0013's test.** 59 argued it
  does because you can name its forgone twin. That tests whether the
  *condition* is pre-committed, not whether the **earn** has a twin — a
  milestone also sits on a pre-committed streak and still has none. 0013
  closes with *"do not let that exception become a precedent"*, and a
  perfect-day bonus is exactly that precedent.
- **The perfect-day shape is not the cheaper one.** Its trigger is
  exploitable today (freeze two Allowances → the day returns
  `ALL_SATISFIED`), needs fresh pause/shield rulings, and costs a nested
  global walk. The per-commitment input is already the loop variable.
- **Correction re-pricing is not "the hardest part."** Under re-pricing
  it is simply correct: a shorter streak means the days after it were
  worth less, and LVTM-0026 recomputes that on every read anyway.
- **59's point 4 conflated two things.** The *streak* varies per entity
  per day and is a fold; the *curve* is global and constant. Only the
  latter was ever a versioning question, and the answer is no.

## Implementation

⚠️ Read [LVTM-0030](../../docs/adr/0030-consistency-re-prices-the-unit.md)
first — several of these have a trap the diff will not show.

1. **`core/economy_price.py`** — add `CONSISTENCY_RATE = Fraction(101, 100)`
   and `CONSISTENCY_CAP = Fraction(2, 1)` beside the two existing shares.
   Add `consistency(streak_entered: int) -> Fraction`. Give `price` a
   `streak_entered: int = 0` parameter and multiply by it. Leave the
   `del met` comment and its reasoning intact — it is now load-bearing
   for two ADRs, not one.
2. **`core/economy_events.py`** — `PricedEvent.xp` becomes `Fraction`.
3. **`core/economy_habit_units.py`** and **`core/economy_allowance_units.py`** —
   pass the streak **entered** (`streak_after[i-1]`, `0` at `i = 0`) into
   `price`, at **all four** call sites in each. ⚠️ Do **not** pass
   `streak_after[i]` — it is zero on a `FAILED` period and would give every
   miss ×1.0 against its twin's ×1.49, breaking LVTM-0013's mirror silently.
   ⚠️ Leave `is_milestone_streak(streak_after)` reading the streak *reached*.
4. **`core/economy_fold.py`, `economy_level.py`** — sum `Fraction`s; round
   once at each figure (`growth`, `forgone`, `lost`, `level`).
5. **`bot_ops/execute_writes.py`** — append ` · ×{consistency:.2f}` to
   `completion_receipt_text`. The streak is already computed on line 215.
   ⚠️ **Off by one on purpose**: `current_streak` includes the completion
   just logged, but the price used the streak *entered*. `streak 41` must
   render `×1.49` (`1.01^40`), never `×1.50`. Computing the factor from the
   streak in the receipt string is the obvious wrong move, and nothing
   raises when you make it.
6. **`core/economy_goal_task_units.py`** — untouched. Goals and Tasks
   price at ×1.0.

## Tests

⚠️ CLAUDE.md: *a test that cannot fail is not coverage.* Prove each by
reintroducing the bug and watching it fail.

- **The mirror holds.** For the same entity and date, the realized and
  Forgone prices are equal at every streak length. Reintroduce by passing
  `streak_after[i]` instead of `streak_after[i-1]` — a fixture with a
  `FAILED` period at a long streak must fail this.
- **Day one is ×1.0.** The first period of a fresh Habit prices exactly at
  `rate × weight`. This is the ticket's title, made executable.
- **The cap binds.** Streak 70 and streak 365 price identically.
- **1% is visible per day.** Days 1–19 of a 5-XP Habit produce *distinct*
  growth totals. ⚠️ This is the test that fails if anyone rounds per unit;
  it is the whole reason `PricedEvent.xp` is a `Fraction`.
- **A Correction re-prices forward.** Correct day 10 of a 40-day streak to
  not-met; days 11–40 must each re-price downward, and `xp_high_water` must
  be permitted to fall. A Backfill on the same fixture must not lower it.
- **A break scales.** Breaking a 100-day streak costs more than breaking a
  70-day one by more than the flat ratio.
- **Goals and Tasks do not escalate.** A dated Task completed after a long
  Habit streak prices at `rate × weight` exactly.

## Follow-up left open, deliberately

Consistency rewards **depth in one commitment**. The ask was phrased as
breadth across a complete day, and the answer here only covers it
indirectly — someone completing the full day every day has every
commitment's Consistency climbing at once. The person not served is the
one at five-of-six forever, who gets no distinct signal for the completed
day. If that absence is felt in use, it is a new ticket with its own
argument, not a term added to this one.
