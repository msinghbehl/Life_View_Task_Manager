# 12 — Dashboard, Daily view & calendar heatmap

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [05-view-grammar-and-widget-kit](../shipped/05-view-grammar-and-widget-kit.md) ✅, [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

What do the **time views** show — the surfaces that draw from every Area
rather than one?

[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
established that these are a different kind of thing from the Area views:
nothing is tagged `Daily`, and the dashboard is where, in the user's
words, *"metrics from all of them converge."*

### The three surfaces

- **The Daily view** — today's due Tasks, today's Habits, live Limit
  gauges, plus **Open Loops** (dateless Open Tasks, oldest-first, per
  ticket 01). The one screen that has to work at 7am.
- **The main Dashboard** — the convergence surface. Which metrics, at
  what granularity, and what's the single thing you see first?
- **The calendar heatmap** — the "X marks on days I completed things"
  idea. Per-Area, per-Goal, or global? Or switchable, and if switchable,
  what's the default?

### What must be settled

- **What earns a mark on the heatmap.** Habit completions only, or Tasks
  too? Does a day under a Limit count? Does a **shielded** period get its
  own mark (ticket 01 says a shield shows as its own mark, never a
  completion — confirm how that reads visually)?
- **How Areas appear on the dashboard.** Six Areas plus user-added ones
  can't each get a tile forever. Does the dashboard show all Areas, the
  active ones, or a fixed set you choose?
- **Overdue Goals** pin to the top of the dashboard with a daily nudge
  (ticket 01). Confirm placement and what "pinned" costs the rest of the
  layout when three Goals are overdue at once.
- **Where XP and level live**, if anywhere — coordinate with
  [09 — Progression](../shipped/09-progression-xp-levels.md), which owns the
  economy and flags the risk that an invented score becomes noise. This
  ticket owns whether it's on the dashboard and how loudly.
- **Per-Area XP breakdown** — now possible, since every Ledger entry
  stamps its Area (02 D10). Is "78% of my XP this month was Work" a thing
  you want to see? It's the most direct answer to *am I actually living
  the way I think I am*, which is arguably the whole point of the
  dashboard.
- **The `Unsorted` count** (02 D7) — it surfaces here. How prominent, and
  at what count does it start nagging?
- **Daily vs Dashboard: are they two screens or one?** Worth asking
  directly rather than assuming. If the dashboard is what you open every
  morning, the Daily view may be its top half.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

Unblocked. "How much is left today" is a primary daily surface, so this
ticket owns two calls 10 deliberately did not make:

- **How many gauges before the dashboard becomes wallpaper**, and which get
  promoted — a Cap at 90% consumed is more urgent than one at 10%, but a
  dashboard that reorders itself daily is hard to read.
- **How a breached Allowance ranks against an overdue Goal** for attention.
  Both claim the top of the page.
- **The heatmap gains a shielded mark for Allowances** as well as Habits
  (10 D10) — and a breached day should read differently from a missed one,
  since a breach records an **overshoot magnitude** and a miss does not.

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

- ⚠️ **Mobile-first is a hard constraint, not a preference** (03 D11). The
  iPhone is a primary *viewing* surface, not just a capture surface —
  Telegram handles capture, but browsing goals, streaks and gauges happens
  on the phone. Design for a phone screen first and expand to the Mac;
  do **not** design a desktop dashboard and squeeze it.
- **Views are served as static Vite/React/TS from the same FastAPI
  process**, reachable only over Tailscale — no public URL, no login screen
  to design ([LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md)).
  It runs under real HTTPS via `tailscale serve`, so **Add to Home Screen**
  is available and the app can launch chrome-free with an icon; a manifest
  and icon set are in scope.
- **URL as state** — filters, sort, active Area, date range. This matters
  more than usual here: a view *is* a saved question (02 D6), so one that
  cannot be expressed as a URL is not really saved.
- **Every displayed number is folded server-side on read**, never cached
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)). Use
  TanStack Query for server state; do not mirror streaks, `Remaining` or XP
  into a client store, which would create a second source of truth.
- **Amounts arrive as scaled integers** and are formatted client-side —
  `1200` renders as `$12.00`, `25` as `2.5 lbs`
  ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)).
  Currency is **`USD`**; `KCAL` is now **`CALORIES`**; **`POUNDS`** is new.
- **The heatmap grid renders Sunday-first**
  ([LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md)).
  Note that N-per-week Habits streak in *anchored* weeks that will not line
  up with those columns — the grid is a grid of **days**, which are
  unambiguous. Shading whole weeks by outcome would require deciding whose
  week you mean.
- **An offline gap exists and is unsolved.** Behind Tailscale with no
  signal, nothing is viewable. Recorded on the map's *Not yet specified*;
  a read-only service-worker cache is the obvious answer if these views
  turn out to be worth caching.

## Settled since this ticket was written — [04 — Telegram bot evolution](../shipped/04-telegram-bot-evolution.md)

- **A second drainable queue to surface.** Alongside the `Unsorted` count
  (02 D7) there is now an **Unclassified** count (04 D8): raw captured text
  held after the classifier failed outright — the model was unreachable or
  returned garbage twice. Deliberately *not* an Item, because it is not yet
  known what it is. Design the two as a pair; both must read as queues that
  drain rather than permanent badges.
- ⚠️ **Unclassified is more urgent than Unsorted.** A misfiled Item is
  cosmetic; a held row might be an **Entry** (so a gauge is under-counting)
  or a **Completion** (so a streak breaks at midnight for something you
  actually did). It should rank accordingly in whatever attention ordering
  this ticket defines.
- **`Remaining` already has a text rendering** (04 D7) — every Telegram
  write receipt states the resulting gauge, and `/remaining` lists them all.
  That is a fallback for Tailscale being off, not a competing design; the
  dashboard gauge is still this ticket's. Worth knowing the number is
  reachable two ways when deciding how many gauges earn dashboard space.
- **Streaks, Goals, XP and the heatmap stay web-only** (04 D7) — the bot
  deliberately does not render them, so this ticket remains the single
  place they are designed.

## Settled since this ticket was written — [05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)

**Unblocked**, with two things handed to this ticket to finish and one
mechanism to spend.

### ⚠️ This ticket fills the bottom-bar slots

05 D4 settled navigation as a **fixed bottom bar plus a scrolling Areas
hub** — the bar never grows, the hub absorbs Area #15 and saved view #9. But
05 deliberately did **not** name the slots, because the list depends on this
ticket's own open question: *"Daily vs Dashboard: are they two screens or
one?"* Answer that and the slots follow.

The rule 05 set: a slot is for something opened **daily**; everything else
lives in the hub. `pinned` on the **Area** row floats your daily Areas to the
top of the hub, so an Area does not need a slot to be reachable fast.

### The gauge-ranking question now has a mechanism

"How many gauges before the dashboard becomes wallpaper" can be answered with
05 D3's existing machinery rather than new invention: **`pinned` on the
entity row, then computed urgency** (breached first, then nearest to bound).
So the decision is a *policy* one — how many pinned gauges the dashboard
shows, and whether an unpinned breached gauge can push its way in — not a
data-model one. 05 D3 also recorded the failure mode to design against: a
page that reorders itself daily is hard to read.

### `Unsorted` and `Unclassified` have a destination

05 D6 put both queues on **`/inbox`**, Unclassified first, deliberately
outside the view grammar. This ticket still owns their **prominence** on the
dashboard and at what count they start nagging; 05 owns where the tap lands.
Note the Inbox's empty state is a **win** (`drained`, "✓ Inbox clear"), which
is distinct from empty-and-correct — so a zero count is worth rendering as
success rather than hiding.

### Other inherited constraints

- **Heatmap is a kit widget** (05 D5), scope-bound like the rest. Whether it
  is per-Area, per-Goal or global is still this ticket's call — but it is
  expressible either way, since `areas:*` is a legal scope.
- **`ProgressionBadge` exists in the kit**; 09 owns the economy, 05 owns the
  rendering, and this ticket owns whether it is on the dashboard and how
  loudly.
- **Every state is a URL** (05 D10), so a dashboard tile can deep-link to the
  exact filtered question behind its number.
- **One endpoint per widget type** (05 D9) — a dashboard drawing from every
  Area is N parallel requests, not one fat call. Worth knowing when deciding
  how much converges on one screen.

## Settled since this ticket was written — [13 — Measured Goals](../shipped/13-measured-goal-reading-log.md)

- **One more widget competes for dashboard space.** 13 D6 made the kit eight
  with **`MeasureChart`**, and a chart is physically larger than every other
  widget in the kit — it is the first one that cannot shrink to a row. That
  sharpens this ticket's own "how many gauges before the dashboard is
  wallpaper" question rather than adding a new one; the mechanism to spend is
  still `pinned` plus urgency ordering (05 D3).
- **A second `Pace` exists** (13 D4), on Dated measured Goals. If the
  dashboard surfaces Allowance Pace, decide whether Goal Pace joins it or
  stays on the Goal.
- **Nothing new lands on the heatmap.** Measured Goals do not streak (13 D5)
  and have no period outcomes, so there is no per-day mark to draw. A
  weigh-in cadence appears on the heatmap only as the **Habit** it is.

### Settled since this ticket was written — [09 — Progression system](../shipped/09-progression-xp-levels.md)

This ticket inherits the whole progression surface, plus one hard constraint.

- **The growth panel** is a new primary surface: a windowed XP figure that
  **always carries its `since` date**, a window picker (30d / 6mo / 1yr /
  all), and the **per-Area breakdown**, which 09 D1 makes the load-bearing
  read rather than a nice-to-have. ⚠️ **Never render an unbounded lifetime
  total** — [LVTM-0012](../../docs/adr/0012-xp-is-windowed-growth-from-a-baseline.md)
  exists to prevent exactly that, and it will look like a missing feature.
- **Lost and Forgone are two figures, not one**, and are displayed together:
  a loss prices accumulated state that was destroyed, forgone prices activity
  that never happened. Showing only one understates the month; merging them
  double-counts it.
- **The Level** is the one unwindowed figure, moves a handful of times a
  year, and never falls — so it wants a treatment closer to a milestone
  marker than to a progress bar competing for attention.
- ⚠️ **Hard constraint on the coaching note** (09 D12): its figures are
  **generated, not folded**, so they can disagree with the folds. Render it
  as commentary *beside* the authoritative numbers, never as the number
  itself — otherwise the dashboard quotes two different values for the same
  month with nothing to arbitrate between them.

Per 05's rules all of this is scope-bound and resolves itself from the view's
scope, so the per-Area breakdown is the same widget pointed at one Area.

## Settled since this ticket was written — [07 — Notifications](../shipped/07-notifications-motivational-nudges.md)

07 changes what this ticket **is**, in a useful way: it hands over a defined
inventory instead of a blank page.

**Every fact the notifier declines to push becomes this ticket's problem, by
construction.** [LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)
rations pushes to questions only, so the dashboard is where the facts land —
and the list is now enumerable rather than open-ended:

- Both **Pace** figures — Allowance and Goal (07 D7). The push mentions a
  projected miss *once per period*; every other day, the dashboard is the
  only place the number exists.
- **XP** and the windowed growth panel — 09 D13 already made this web-only.
- The **coaching note archive**. 07 D6 delivers the current month in chat,
  but past notes are stored and have nowhere else to live.
- The **`Unsorted`** and **Unclassified** queue counts, which appear as a
  Check-in tail line and otherwise live here (04 D8, 05).
- **Shield** pools, **best** streaks, **slip counts** — all facts, none
  answerable, so none pushed.

Two consequences worth taking seriously:

- ⚠️ **This surface only works with Tailscale on**, and 07 made the chat
  strictly more capable in the meantime. So the split is now sharp: chat
  gets *what needs an answer and what just happened*, the dashboard gets
  *everything you might go looking for*. Design for someone arriving here
  deliberately, not someone being alerted here.
- **An Overdue Goal's dashboard pin is now its primary guarantee of
  visibility, not its secondary one.** 07 D9 capped the Check-in at three
  stake-ranked questions, so an aging Overdue Goal **fades from the push**
  by design ([LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)'s
  logic — structure punishes, the notifier does not). CONTEXT.md's "daily
  nudge" was amended accordingly. If the pin is weak here, nothing else
  catches it.

See also [14 — Check-in stake ranking](./14-checkin-stake-ranking.md), which
decides which three questions win a slot — the same ordering problem this
ticket faces when deciding what sits above the fold.
