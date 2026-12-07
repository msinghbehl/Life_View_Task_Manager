# LVTM-0019 — A Goal absorbs what serves it

Decided 2026-08-29 in
[11 — The six Area views](../../updates/shipped/11-area-views-spec.md)
(D3, with D6 and D7). **Amends
[02 D4](../../updates/shipped/02-categorization-life-domain-taxonomy.md)'s
rendering clause; its model is untouched.** ⚠️ **Scope clarified 2026-08-29 by
[12](../../updates/shipped/12-dashboard-and-heatmap.md) D7 — see *What
"nowhere else" means* below.**

**A Goal renders as one block containing everything linked to it — its chart,
its Habits, its Allowances, and contributing items from other Areas. Anything
linked appears there and nowhere else.**

```
┌─ Reach 180 lbs ──────────────── 62% ─┐
│  [chart with Pace line]              │   measured Goal — 13 D6
│  ─────────────────────────────────── │
│  serving it                          │
│    Log weight daily      ▪▪▪▪▪□▪  14d  │   linked Habit — 13 D5
│    Calories ≤ 2100     ▪▪▪□▪▪▪  27/30│   linked Allowance — 10 D11
│    Negotiate a raise         [Work]  │   contributing item — 02 D4
└──────────────────────────────────────┘
```

The standalone Streaks section then holds **only** Habits and Allowances that
serve no Goal.

## ⚠️ What "nowhere else" means

**This is a per-surface composition rule, not a global visibility rule.**
"Nowhere else" means *nowhere else on a surface that renders the Goal block*.

A surface that renders no Goal blocks has nothing to absorb into, so a linked
Habit or Allowance renders there standalone. `Today`
([LVTM-0020](./0020-today-acts-growth-reviews.md)) is the case that forced the
clarification, and reading the rule globally destroys it outright:

- the gym Habit is linked to the weight Goal → **"Habits today" is empty**;
- the calorie Cap is linked to the weight Goal → **the calorie gauge does not
  exist**, on the one surface 11 D1 handed every live gauge to.

⚠️ Under the strict reading, **linking a Habit to a Goal would delete it from
your morning** — so linking, the behaviour 02 D4 and this ADR both exist to
encourage, would become a punishment. The duplication this ADR prevents is
always *intra-page*: one subject appearing as three widgets on one screen.

## What went wrong without it

Body weight produced **three widgets from three entities** — a Goal, a
`MeasureChart` of its readings, and a "weigh in daily" Habit streak, which
[13 D5](../../updates/shipped/13-measured-goal-reading-log.md) deliberately
made a *linked Habit* rather than a property of the Goal. All three concern
one subject; the page said so nowhere. Scaled up, a Financial page showed a
savings Goal, a no-spend Habit and a frivolous-spend Cap as three unrelated
things.

## Why it needed nothing new

This is [10 D11](../../updates/shipped/10-limits-and-allowances.md) taken
literally rather than invented: *"Allowances link to Goals but do not move the
progress percentage — they show as what serves it, like Habits."* That is a
layout instruction that had never been carried out.

Every link it reads already exists — 01 for Habits and Tasks, 10 D11 for
Allowances — so this adds **no table and no column**. The relationship is the
one 02 D4 built the cross-area model on; only where it draws changed.

## What it settled elsewhere

- **13 D6's open question dissolved.** `MeasureChart`'s position in the fixed
  order was never specified because it has none — a measured Goal's chart is
  inside its Goal, and a chart without a Goal is not a renderable thing.
- **02 D4's separate "contributing" group disappeared.** A contributing item's
  only reason to be on the page is its Goal link, so anywhere but under that
  Goal is somewhere it has no reason to be. It carries an **Area badge**, which
  is what keeps 02 D4's point visible: you can see that a `Financial` Goal is
  being moved by `Work`-shaped effort.
- It is most of why
  [LVTM-0017](./0017-every-area-page-is-the-generic-layout.md) could refuse
  every bespoke page. The strongest case for hand-writing `Fitness` was that
  its weight story needed composing; composing it *generically* removed the
  case and fixed five other Areas at the same time.

## The two edges

- **A Habit or Allowance serving two Goals appears under both.** That is
  correct, not duplicated — it is making two claims, and 02 D4's whole
  argument is that the link carries the meaning.
- **An item whose Goal is filtered out does not render.** If the Goal is
  `Achieved`, or excluded by the widget's `status`, its children have no host.
  Accepted rather than patched: work serving a finished Goal is finished. If
  this ever bites, the fix is the widget's `status`, not an orphan section —
  reintroducing one would undo this ADR.
