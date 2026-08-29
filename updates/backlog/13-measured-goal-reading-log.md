# 13 — Measured Goals: levels vs. sums, and the reading log

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [03-backend-data-architecture](../shipped/03-backend-data-architecture.md) ✅

## Question

Does a Goal with a numeric measure get its own **append-only log of
readings**, rather than a single overwritten `current_value`?

## Why this surfaced

A weight tracker — "lose 20 lbs in 2 months, about 2.5 lbs a week" —
does not fit anything already modelled, and the reason is sharper than it
first appears.

**Ticket 10 built Entries to add up.** `Remaining = bound − Σ Entries` is
correct for dollars, calories and minutes: each Entry is a *transaction*,
and the total is their sum.

**Weight is not a sum, it is a level.** You weigh 200, then 197.5, then
195 — each reading **replaces** the last. Summing weigh-ins produces
nonsense. Progress is `(start − latest) ÷ (start − target)`.

So levels and sums were already two different mechanisms in this system,
and nobody had noticed, because no example until now needed a level.
Ticket 01 gave Goals a `current_value`, which *is* a level — so the
mechanism exists, it has just never been examined.

## What this ticket owns

- **Is one `current_value` enough, or does a measured Goal need a log?**
  The user wants a weight *chart*, not a single number — and a chart needs
  history. But a log on a Goal starts to look like an Entry log, and the
  two must not quietly converge (that is exactly the merge
  [LVTM-0004](../../docs/adr/0004-period-outcomes-not-a-merged-entity.md)
  refused for Habit and Allowance).
- **Where does "2.5 lbs a week" live?** Three candidates, and they are not
  equivalent: a derived *pace* toward the Dated Goal (like an Allowance's
  `Pace`, informational only); a real **Floor Allowance** with its own
  streak; or nothing at all, just a number the countdown implies. Note
  that reading a level and logging a weekly delta would **double-count** if
  both existed.
- **Does a level measure ever earn a streak?** "Weighed in this week" is a
  Habit; "lost 2.5 lbs this week" is an outcome you do not fully control.
  Ticket 10's shield/streak machinery assumes the period outcome is a
  consequence of your own logging, which may not hold here.
- **Absorbs an existing map question:** whether Goal `current_value` is
  ever updated automatically or is always entered by hand.

## Already fixed by [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

- **Amount-plus-unit is one shared value type** (03 D4), used by Allowance
  bounds, Entry amounts *and* Goal target/current values. Whatever this
  ticket decides, the storage is precision-safe already.
- **`POUNDS` is in the Unit enum** at 1 dp. Fractional readings like
  `197.5` are stored as `1975` tenths — fractions work, floats never.
- **Nothing derived is stored** (03 D8). If a reading log is introduced,
  progress percentage is folded from it on read, never cached.
- **Rows are never hard-deleted** (03 D7); a mis-typed reading would be
  voided via `deleted_at`, as Entries are.

## Settled since this ticket was written — [04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)

**The capture shape is fixed and deliberately fold-agnostic — the fold is
still entirely this ticket's.**

- The Telegram bot emits a **`GoalProgress` operation** carrying
  `amount + unit + target Goal` (04 D11). "read 40 pages" and "weighed 182"
  both produce one. The bot never decides whether that log **sums** or
  **replaces** — that is a property of the Goal, and this ticket's call.
- This was free rather than a concession: `CONTEXT.md` already makes
  amount-plus-unit **one shared value type** across Allowance bounds, Entry
  amounts and Goal target/current values, so the bot's extraction job is
  identical whichever it points at — parse a decimal, resolve a unit, scale
  to an integer per
  [LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md).
- **Deferring capture until this ticket resolved was considered and
  rejected**, on the grounds that the likeliest first measured Goal is a
  reading log and you finish a chapter in bed, not at a laptop.
- **Whatever this ticket decides, the bot's operation does not change.**
  If the answer is a reading log with a `latest`-style fold, it folds; if
  readings sum, they sum. Check that assumption holds against whatever you
  land on — if it does not, 04 D11 needs revisiting rather than quietly
  bending.
- **Backdating is free** (via
  [LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)): "weighed
  182 on Tuesday" needs no repair path, because nothing derived is stored
  and the next fold simply reads differently.

## Settled since this ticket was written — [05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)

05 fixed the widget kit at **seven** components, and none of them plots a
series over time. So if this ticket decides a measured Goal gets an
append-only **reading log**, it also adds the kit's **eighth widget** — a
chart — and 05's rules apply to it unchanged:

- It must be **scope-bound** (05 D3): "every measured Goal in this Area",
  ordered by `pinned` then urgency — not a chart you place and point at
  Goal #4.
- It gets **its own endpoint** (05 D9), so a reading arriving invalidates the
  chart alone.
- It needs a **`reason` for empty** (05 D8): a measured Goal with one reading
  and no trend yet is empty-*and-correct*, and must not read as broken.

That is a real cost to weigh against a single overwritten `current_value`,
which needs **no new widget at all** — `GoalProgress` already renders it.
The chart is the strongest argument *for* the log and the largest piece of
work it drags in; price them together.
