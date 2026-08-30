# LVTM-0021 — The alert zone admits what nothing will re-announce

Decided 2026-08-29 in
[12 — Dashboard, Daily view & calendar heatmap](../../updates/shipped/12-dashboard-and-heatmap.md)
(D3–D6, with D14 and D16).

**`Today` is a fixed section order that never moves, beneath an alert zone
that is absent on a good day. A condition is admitted to the zone by one
rule, not by a list:**

> **The alert zone holds a persistent, decaying condition that nothing will
> re-announce.**

Two things qualify:

- **`Unclassified` ≥ 1** — a held row got a receipt when it was held, days
  ago, and nothing mentions it again. It decays: a held **Completion** breaks
  a streak at midnight, a held **Entry** means every gauge on the same page is
  under-counting (04 D8).
- **An Overdue Goal** — caused by *time passing*, the one class of event that
  produces **no write**, so nothing announced it; and after 07 D9 capped the
  Check-in at three, nothing keeps announcing it.

The zone is **uncapped**, ordered `slips exhausted first, then days overdue`.

## What went wrong without it

The ticket carried the question as a contest — *how does a breached Allowance
rank against an overdue Goal* — and every "settled since" section added
another claimant: at-risk streaks, near-bound Caps, Pace misses, two queue
counts. That is [LVTM-0015](./0015-a-push-is-a-question.md)'s eighteen-item
problem in a smaller frame: **a list must be defended item by item forever,
while a rule defends itself.**

The two shapes it replaces both fail. Pure urgency ranking was already
rejected by [05 D3](../../updates/shipped/05-view-grammar-and-widget-kit.md)
— *a page that reorders itself daily is hard to read, and muscle memory never
forms.* But a wholly fixed page lets you scroll past an overdue Goal, and
07 D9 removed that Goal's push protection **on the assumption this pin was
strong**.

## Why a breach is refused

LVTM-0015's move was noticing that every *win* is caused by a write you
performed, so it rides that write's receipt for free. Run it on failures:

**A breach is caused by your own Entry crossing the bound.** 04 D7 already
told you, in the same second, in a chat that survives Tailscale being off. It
is not news. It also does not decay — 10 made the breach **binary**, the
verdict settles at period close, and the next period clears it.

So a breach renders **inside the gauges section**, sorted first by 05 D3's
existing urgency order. It was never in the same contest.

At-risk streaks and near-bound Caps are excluded by the same test without
being argued about: 07's evening **Last Call** re-announces both.
`Unsorted` is excluded too — 04 D8 called it cosmetic, and nothing about a
misfiled Item decays. It sits in a quiet inbox row **with no threshold**,
because a *"nag at 20"* is a number someone picked and would need defending
forever.

## Why uncapped

07 D9 capped the Check-in because *nine at 08:00 is a message nobody
answers*. Neither half survives the move to a page: a push **interrupts** and
a long push is **unanswerable**, while a page you opened deliberately has
unlimited vertical space.

What transfers is
[LVTM-0014](./0014-structure-punishes-the-economy-rewards.md): **structure
punishes, the economy rewards.** An overdue list that takes over your home
screen until you deal with it *is* the structural punishment, delivered by
the layout rather than by XP — the consistent completion of 07 D9 rather than
a second helping of it.

This generalises across the whole screen: **`Today` truncates nothing.** No
`+N more` on anything representing an outstanding obligation; the page is as
long as your commitments are. The one collapsed item is `Unclassified`, which
is a **pointer** to the screen 05 D6 built to hold those rows, not a
truncation.

## The costs, recorded rather than smoothed

- **On a bad month the day's gauges start below the fold.** The only drain is
  resolving, extending (capped at 3 by 01 D5) or abandoning the Goal. That is
  the intended pressure and it is real.
- **[06 — UI mockups](../../updates/shipped/06-ui-mockups.md) inherits a page
  with no fixed height**, so a card grid or fixed-viewport dashboard
  composition is unbuildable.

## The edge

Adding a third admitted kind requires beating the rule, not lobbying for the
kind. The two live tests are: *does anything else announce this?* and *does
it get worse if ignored?* Anything answering "yes, something announces it"
belongs to that announcer — usually 07's Check-in, Last Call, or a write
receipt.
