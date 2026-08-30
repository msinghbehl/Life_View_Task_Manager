# LVTM-0022 — The heatmap is the XP economy, drawn

Decided 2026-08-29 in
[12 — Dashboard, Daily view & calendar heatmap](../../updates/shipped/12-dashboard-and-heatmap.md)
(D10, with D11 and D15).

**A day's mark is `satisfied ÷ required`, never a count of things done.**

```
mark(day) = satisfied(day) / required(day)

required(day)  = scheduled Habit periods closing that day
               + Allowance periods closing that day
               + dated Tasks due that day
satisfied(day) = those that were met
```

Six states, Sunday-first, **7 columns with weeks running downward**
([LVTM-0008](./0008-period-alignment-follows-reconciliation.md)):

```
  S  M  T  W  T  F  S      ·  nothing was due
  ·  ■  ▣  ■  □  ■  ·      □  required, none met
  ·  ■  ■  ▤  ■  ▣  ·      ▣  partial
  □  ■  ■  ■  ▤  ■  ·      ■  all satisfied
  ·  ■  ▣  ■  ■  ■  ■      ▤  shielded  — never a completion (01, 10 D10)
                           ▒  paused    (01 D7)
```

## What went wrong without it

A volume heatmap shades darker for ten trivial Tasks. That is the
**trivial-Task farm**
[LVTM-0013](./0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md) was
built to kill, rebuilt in pixels where the economy cannot reach it — and it
would visibly disagree with the XP panel two screens away, with nothing to
arbitrate between them.

The fix was already written: *you can only earn what you could have forgone.*
Applied to a day, it makes the grid **one fold rendered two ways** instead of
a second, competing account of the same life. Dateless Task completions and
captures earn no mark, exactly as they earn no XP.

## The state that matters most

⚠️ **A day with nothing due must never look like a day you failed
everything.** `·` and `□` are different marks.

Otherwise a deliberate rest day reads as a hole in your record — punishing
the exact behaviour `Paused` and the weekday-set schedule were designed to
protect (01 D5: *non-scheduled days are not periods*). This is the one place
a heatmap can do real harm, and GitHub-style grids get away with omitting it
only because commits are notionally always due.

## What is refused

- **A seventh state for a breached day.** 10 D10 asked for one, since a breach
  records an overshoot magnitude and a miss does not. Refused for
  [LVTM-0014](./0014-structure-punishes-the-economy-rewards.md)'s own reason:
  **overshoot is recorded and displayed but never priced**, so accurate
  logging is never punished — and a darker square on a permanent record is a
  *display* that functions as a punishment. Someone who suspects a breach
  draws a worse square learns to log a smaller number. The magnitude appears
  on tap, where there is room to say what it means.
- **A scope picker.** The heatmap is a kit widget and 05 D3 binds every widget
  to its view's scope; a picker inside it is a second navigation system whose
  state either escapes the URL (05 D10) or gives one view two routes. It
  renders **global on `Growth`** and **per-Area at the foot of each Area
  page** — one line inserted into 11 D6's order, below Streaks, leaving Goals
  the fold.
- **A per-Goal grid.** [LVTM-0019](./0019-a-goal-absorbs-what-serves-it.md)'s
  Goal block already draws each linked Habit's streak strip, so a grid inside
  it would draw the same data twice in one card.

## What it exposed

Specifying `required(day)` forced the question *what was required on a day in
the past* — and the answer is *whatever the entity's configuration says
today, refolded on every read*. 09 D7 versioned the **multiplier** (`weight`,
`xp_rates`) and left the **quantity** — a Habit's schedule, an Allowance's
`amount` and `period` — mutable, so tightening a Cap silently re-judges every
past period. [LVTM-0006](./0006-nothing-derived-is-stored.md) makes this
worse rather than better, since no stored verdict shields history.

✅ **Resolved by
[15 — Versioning the counterfactual](../../updates/shipped/15-versioning-the-counterfactual.md)**
and recorded as
[LVTM-0024](./0024-anything-the-closed-period-fold-reads-is-versioned.md),
which takes *this ADR's own formula* as the test for what must be versioned:
**a field is versioned iff `satisfied ÷ required` reads it.** `required(day)`
therefore reads **as-of-the-date** configuration, and this fold is now stable
over configuration changes.

⚠️ It found three fields neither this ADR nor 15 had listed, and they are
worse than a re-priced quantity because they **erase** a requirement rather
than re-judging it: `Habit.state` (pause today and every past period becomes
not-due — the grid greys backwards), `Allowance.active`, and `Task.due_date`
(move Monday's missed Task to Friday and the `□` heals).

## The edge

N-per-week Habits streak in *anchored* weeks that will not line up with the
grid's columns. That is fine and deliberate: the grid is a grid of **days**,
which are unambiguous. Shading whole weeks by outcome would require deciding
whose week you mean.
