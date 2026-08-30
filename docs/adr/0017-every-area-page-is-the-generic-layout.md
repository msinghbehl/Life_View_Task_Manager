# LVTM-0017 — Every Area page is the generic layout

Decided 2026-08-29 in
[11 — The six Area views](../../updates/shipped/11-area-views-spec.md)
(D5, with D1 and D4 as the working). **Supersedes
[02 D6](../../updates/shipped/02-categorization-life-domain-taxonomy.md).**

**There are no bespoke Area pages. `Fitness` and Area #7 render through the
same component, and any improvement to it reaches both.**

02 D6 made the six seeded Areas *hand-designed pages, not generated ones*,
each with Area-specific widgets beyond the shared kit. Ticket 11 existed to
specify those six pages and instead found that none of them earns one.

## Why the argument for bespoke never closed

[LVTM-0010](./0010-views-are-scopes-not-stored-layouts.md) had already made
every widget resolve itself from a scope, so pointing the generic layout at
`Fitness` produced gauges, streaks, goal progress, task lists and the
contributing group **without being told to**. That left "bespoke" needing a
justification on *arrangement*, since it had none left on inventory.

Three candidates were tried, and each collapsed into a generic improvement:

| Candidate | What happened |
|---|---|
| Fitness's weight story — Goal, chart and weigh-in streak as three widgets | Became [LVTM-0019](./0019-a-goal-absorbs-what-serves-it.md), which fixes it for every Area |
| Leisure's ceiling rather than a floor | `Cap` vs `Floor` is a rendering detail inside one `StreakPanel`, not a page shape |
| Career's loss to Work needing a cross-scope comparison | Became the `AreaShare` widget — see below |

The third is the one worth recording, because it briefly looked like a
**test**: *a bespoke page earns itself when it needs data from outside its
own scope*, since LVTM-0010 binds widgets to the view's scope and comparing
Career against Work needs two Areas.

The test does not survive
[09 D1](../../updates/shipped/09-progression-xp-levels.md). Its figure is
*"your Career Area earned 4% of your growth this month"* — a percentage whose
**denominator is the whole economy**. The widget was already reading every
Area's Ledger rows to compute its own share. Naming the rival costs one more
row out of a `GROUP BY` that was already running, so it is an ordinary kit
widget, and the generic layout renders it everywhere unprompted.

**Nothing was left that a hand-written component could do and the layout
could not.**

## What this buys

Not saved effort — **reach**. Every decision ticket 11 made is now a property
of one layout rather than six components, so a user-added Area arrives
holding all of them: the review-window default, the Goal composition, the
rival comparison, the empty state. That is
[LVTM-0003](./0003-areas-are-extensible-seed-data.md)'s extensibility being
paid out rather than merely permitted.

It also removes a failure mode by construction rather than by discipline.
LVTM-0010 warned [06](../../updates/shipped/06-ui-mockups.md) against *"a
visual language that hand-tunes six Area identities and breaks on the
seventh."* There are no six identities to hand-tune, so there is nothing to
break on the seventh.

## The clause that keeps this honest

An Area page is **a review surface**, not part of the daily loop (11 D1).
This is what let the bespoke question be settled at all: the page is not
trying to be the 7am screen, so it is not competing with the dashboard or
with the bot, both of which answer *"how much am I still allowed today"*
faster — [04 D7](../../updates/shipped/04-telegram-bot-evolution.md) puts the
resulting gauge in every write receipt, and `/remaining` survives Tailscale
being off.

⚠️ This **re-scopes**
[10](../../updates/shipped/10-limits-and-allowances.md)'s claim that the
Remaining gauge is *the primary widget* on Fitness, Financial and Leisure. It
is primary — on the dashboard. On the Area page the same Allowance renders as
a streak, per
[LVTM-0018](./0018-the-window-is-the-mode-switch.md).

## What would reopen this

A genuine need for a component that renders something **no scope can
produce**. The bar is not "this Area feels different"; every candidate that
felt that way turned out to be an improvement the generic layout should have
had. If one ever clears it, note that LVTM-0010 already supplies the
mechanism — a bespoke page is a component keyed to an Area's stable id — so
reopening this costs no data-model change. Only this rule stands in the way,
and it should be argued with, not quietly bypassed by adding a sixth
one-off.
