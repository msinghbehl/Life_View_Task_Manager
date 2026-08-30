# 12 — Dashboard, Daily view & calendar heatmap

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl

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

### Settled since this ticket was written — [11 — The six Area views](../shipped/11-area-views-spec.md)

**This ticket gains the live surface 11 gave up.** 11 D1 made an Area page a
*review* surface on the grounds that "how much am I still allowed today"
already has two faster answers — the dashboard, and the bot (04 D7). So the
whole live-gauge question, and every `RemainingGauge` with it, lands here.
⚠️ That **re-scopes 10's claim** that the Remaining gauge is the primary
widget on Fitness, Financial and Leisure: it is primary *on this surface*,
not on the Area pages.

That makes this ticket's own open question — *how many gauges before the
dashboard becomes wallpaper* — both harder and unambiguously its own. Nothing
else in the system now shows a live gauge.

What 11 hands over:

- **The other half of the mode switch.**
  [LVTM-0018](../../docs/adr/0018-the-window-is-the-mode-switch.md) says a
  time horizon is a `window`, never a new widget: this surface renders
  `window=today`, the Area page renders `window=30d`, from one component. So
  "should the dashboard show streak history too" is answered — it is the same
  widget at a different window, and costs nothing.
- **The Goal block, if you use it.**
  [LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md) makes a
  Goal absorb its chart, Habits, Allowances and contributing items. A
  dashboard listing Goals inherits that composition — worth deciding whether
  the dashboard wants the full block or a collapsed row, since the block is
  tall.
- **Per-Area XP has a widget now**: `AreaShare`, the kit's ninth (11 D4),
  showing this Area's windowed share plus the **computed** top-earning rival.
  ⚠️ It renders **only where the scope is exactly one Area**, so the
  dashboard's cross-Area breakdown — this ticket's own "78% of my XP was
  Work" question — is a *different* presentation of the same fold and still
  this ticket's to design.
- **Still yours, untouched**: bottom-bar slots (05 D4), Daily-vs-Dashboard as
  one screen or two, heatmap marks, the `Unsorted` count's prominence, and
  how a breached Allowance ranks against an overdue Goal.

---

## Resolution — 2026-08-29

The ticket's own framing turned out to be the thing in the way. It asked
"Daily vs Dashboard: are they two screens or one?" as a question about
**time horizon**, and every other open question on the list was downstream
of that answer. The split is real, but the seam runs the other way: it is
**act vs review**, and *"Dashboard"* was one word doing two jobs. Naming
them **Today** and **Growth** answered the bottom-bar question 05 D4 was
waiting on, told every other decision where it belonged, and left the
convergence surface with an identity that is not "everything else."

Three of the ticket's listed questions then **dissolved rather than
resolved**: how six-plus Areas share a dashboard (no Area tiles exist),
whether the heatmap is switchable (a scope picker is a second navigation
system), and where shield pools and best streaks go (their entity's row).

The two headline questions were both answered by changing the *form* rather
than adjudicating the *contest*. "How many gauges before it is wallpaper"
is a question about the size of a gauge, not the number of them. "How does a
breached Allowance rank against an overdue Goal" is a contest neither should
enter, once you notice one of them already had its say in a receipt.

And the heatmap, specified properly, exposed a live bug in the schema
underneath it — recorded as [15](../shipped/15-versioning-the-counterfactual.md)
rather than patched here.

### D1 — Two screens, split by purpose: **Today** acts, **Growth** reviews

There is no third thing called a Dashboard.

| | **Today** | **Growth** |
|---|---|---|
| Question | *what do I do, and how much is left* | *how far have I come* |
| Horizon | `window=today` | `window=30d` and out |
| Opened | four times a day, before deciding something | deliberately, weekly-ish |
| Holds | gauges, habits, due, loops, queues | XP, Area share, heatmap, Level, coaching |

The ticket's own hypothesis — *"if the dashboard is what you open every
morning, the Daily view may be its top half"* — is right about the *number*
of screens being negotiable and wrong about the axis. A single screen has to
hold the live gauges **and** the growth panel **and** the heatmap **and** the
coaching archive, which on a phone is roughly ten sections competing for one
fold. 03 D11 makes mobile-first a hard constraint, so that page is wallpaper
by construction — the exact failure this ticket was written to avoid.

The purpose split falls out of 07 instead of being invented. 07 established
that chat gets *what needs an answer and what just happened*, and this
surface gets *everything you might go looking for* — and that second half is
plainly two different errands. Deciding whether to order lunch and asking
whether you are living the way you think you are do not belong on one screen
at one moment.

It also gives 11 D1 a partner. 11 made an Area page a **review** surface;
`Growth` is the cross-Area review surface, and the two now sit at the same
altitude rather than one being a special case of the other.

Recorded as [LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md).

Rejected: one screen, for the reason above. Also rejected: the ticket's
Daily/Dashboard time split, whose fatal property is that **both are opened
at the same moment** — 7am — so one of them is redundant on the trip that
supposedly justifies it, and neither has a claim to being home.

### D2 — Three bottom-bar slots: `Today · Growth · Areas`

05 D4 fixed the mechanism and the rule — *a slot is for something opened
daily; everything else lives in the hub* — and left the list to this ticket.
D1 supplies it. The Areas hub absorbs Area #15 and saved view #9 exactly as
05 designed; `pinned` on the Area row floats the daily ones.

**`/inbox` gets no slot.** 04 D8's requirement is that both queues *"read as
queues that drain rather than permanent badges"*, and a permanent bar slot
carrying a permanent count is the most fixture-like object the app could
own. It is also how `Other` became a junk drawer in Task_IQ: a permanent
home is a permanent identity. The Inbox is reached from its row at the foot
of Today (D9, D14), which is also one tap.

Rejected: a fourth `+` slot for creation. LVTM-0009 makes creation
*configuration*, which is rare; 11 D10's `+ New in <Area>` already covers it
from the surface where the Area is unambiguous.

### D3 — Today is a fixed body under an alert zone that is usually absent

05 D3 rejected pure-urgency ordering for this screen and gave the reason: *a
page that reorders itself daily is hard to read, and muscle memory never
forms.* But 07 D9 capped the Check-in at three stake-ranked questions, so an
aging Overdue Goal **fades from the push by design** — which means a Today
screen you can scroll past an overdue Goal on has no backstop at all.

Both hold, in different regions of the page:

```
┌──────────────────────────────┐   ┌──────────────────────────────┐
│ (no alert zone)              │   │░ ⚠ 2 Unclassified        › ░│  ← zone
│──────────────────────────────│   │░ Overdue · ship deck  3d › ░│
│ Calories  ▓▓▓▓▓░   480  day  │   │──────────────────────────────│
│ Spend     ▓▓▓▓▓▓░  $62  mo   │   │ Calories  ▓▓▓▓▓░   480  day  │  ← body
│ Habits today                 │   │ Spend     ▓▓▓▓▓▓░  $62  mo   │    never
│ Due today                    │   │ Habits today                 │    moves
│ Open loops                   │   │ Due today                    │
│ ✓ Inbox clear             ›  │   │ Open loops                   │
└──────────────────────────────┘   └──────────────────────────────┘
        a good day                          a bad one
```

The zone's **absence is information**: nothing is wrong. The body's order is
identical either way, so you learn one page plus a strip that means *stop*.

### D4 — The zone admits by rule, not by list — and the rule excludes breaches

07 replaced an eighteen-item push list with a test that generates it, on the
grounds that *a list must be defended item by item forever, while a rule
defends itself*. The same problem exists here and takes the same shape:

> **The alert zone holds a persistent, decaying condition that nothing will
> re-announce.**

Two things qualify today:

- **Unclassified ≥ 1.** It got a receipt when it was held — three days ago.
  Nothing mentions it again, and it decays: a held **Completion** breaks a
  streak at midnight, a held **Entry** means every gauge on this very page is
  under-counting (04 D8).
- **An Overdue Goal.** Caused by *time passing*, which is the one class of
  event in this system that produces **no write** — so nothing announced it,
  and after 07 D9 nothing keeps announcing it.

**A breach is refused, and finding out why is what made the rule.**
[LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)'s central move was
noticing that every *win* is caused by a write you performed, so it rides
that write's receipt for free. Run it on failures: a breach is caused by
**your own Entry crossing the bound**, so 04 D7 already told you, in the same
second, in a chat that survives Tailscale being off. It is not news. It also
does not decay — 10 made the breach **binary**, the verdict settles at period
close, and the next period clears it.

So a breach renders **inside the gauges section**, sorted first by 05 D3's
existing urgency order, which is where it was always supposed to be. The
ticket's *"how does a breached Allowance rank against an overdue Goal"* is
not adjudicated; the two were never in the same contest.

At-risk streaks and near-bound Caps are excluded by the same rule without
being argued about: 07's evening **Last Call** re-announces both, which is
precisely what the rule tests for.

Recorded as
[LVTM-0021](../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md).

Rejected: a curated list of alert kinds, which is 07's eighteen-item problem
in a smaller frame. Also rejected: admitting `Unsorted` past a threshold —
see D14.

### D5 — The zone is uncapped

07 D9 capped the Check-in at three because *nine at 08:00 is a message nobody
answers*. Neither half of that reason survives the move to a page: a push
**interrupts** and a long push is **unanswerable**, while a page you opened
deliberately has unlimited vertical space and costs a thumb-flick to pass.

What does transfer is
[LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md):
**structure punishes, the economy rewards.** An overdue list that takes over
your home screen until you deal with it *is* the structural punishment,
delivered by the layout rather than by XP — and it is the consistent
completion of 07 D9, which stripped the push protection **on the assumption
that this pin was strong**. An uncapped pin is the strongest available form
of keeping that promise.

The cost is recorded rather than smoothed: **on a bad month the day's gauges
start below the fold**, and the only drain is resolving, extending (capped at
3) or abandoning the Goal. That is the intended pressure and it is real.

Rejected: capping at three with a `+N more` row, which re-opens the page-shape
variance D3 had just settled and hides the case that most needs seeing. Also
rejected: collapsing Goals into `worst one + N more`, which is a two-row
guarantee bought by making the thing you are avoiding easier to avoid.

### D6 — Zone order: slips exhausted first, then days overdue

`ORDER BY (slip_count >= 3) DESC, days_overdue DESC`.

01 D5 caps extensions at **3** with a permanent slip count, so a Goal that has
burned all three is **terminal** — nothing can rescue its date, and it is a
categorically different object from a Goal that slipped yesterday and has
road left. Sorting by age alone puts the 55-day Goal you quietly gave up on
at the top forever; sorting by exhaustion first says *this one is out of
road* before it says *this one is old*, which matches what you can still do
about each.

**This deliberately does not defer to
[14](./14-checkin-stake-ranking.md).** The two rankings do different jobs:
**14 ranks to *exclude*** — three slots, six candidates, someone loses — while
this ranks only to *order*, since D5 renders everything regardless.
Ranking-to-exclude is load-bearing and earns its own ticket; paying a
spec-level dependency on an unresolved ticket to order a list that is fully
rendered anyway would block 12 on 14 for nothing. A push ranks by
answerability, a page ranks by rot; they may honestly differ.

### D7 — ⚠️ LVTM-0019 is a per-surface composition rule, not a visibility rule

[LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md) says a
Goal's linked Habits and Allowances render inside its block *"and nowhere
else."* Read as written, it destroys this screen:

- the gym Habit is linked to the weight Goal → **"Habits today" is empty**;
- the calorie Cap is linked to the weight Goal → **the calorie gauge does not
  exist** — on the one surface in the system 11 D1 handed the live gauges to.

That is plainly not what 11 meant. The rule was invented to stop body weight
appearing as *three widgets on one page*; the duplication it prevents is
**intra-page**. Today renders no Goal blocks, so there is nothing to absorb
into and nothing to duplicate.

Amended in the ADR rather than left to inference, because the strict reading
is the one a fresh agent reaches from the text, and it produces an empty
screen that looks correct. Under it, **linking a Habit to a Goal would delete
it from your morning** — linking, the thing 02 D4 and LVTM-0019 both exist to
encourage, would become a punishment.

### D8 — Every Allowance gauges, as a **row**; the wallpaper question was about form

The question *"how many gauges before the dashboard becomes wallpaper"* has
been carried across 10, 05, 13 and 11 as a **count** problem. It is a **size**
problem. 11 D6 had already solved an identical-looking one by changing the
form: `AreaShare` stopped competing for a section, became a two-line header,
and the count question evaporated.

A gauge as a **card** is wallpaper at four. A gauge as a **dense row** —
label, bar, number, period — is legible at eight and leaves the day beneath
it visible.

```
⚠ Dining   ▓▓▓▓▓▓▓  -$14  mo    breached — first
  Calories ▓▓▓▓▓░░   480  day   pinned
  Spend    ▓▓▓▓▓▓░   $62 │mo    │ = Pace mark (10 D5)
  Protein  ▓▓░░░░░   62g  day   a Floor, not a Cap
  Screen   ▓▓▓░░░░   42m  day
  Alcohol  ░░░░░░░     2  wk
```

So 05 D3's `pinned` → breached → nearest-to-bound goes back to doing what it
is good at — **ordering**, not excluding — which is the same distinction that
settled D6. There is **no cap and no `show all`**.

**Multi-day periods stay.** A monthly dining budget shows every day of the
month, carries a period label and its **Pace** mark (10 D5), and belongs
here because *"can I afford this lunch"* is a monthly-budget question asked at
noon. Restricting Today to day-period Allowances would push it onto Growth,
which 11 D1 just established is not where live questions go.

Rejected: top-4 with breached push-in. It guarantees a fixed height by
letting the visible set change day to day — 05 D3's failure — and a **Floor**
you are quietly failing all month is exactly the thing that would drop off
the visible four.

### D9 — Body order: `Gauges → Habits → Due today → Open loops → Inbox`

There is a real tension: at 7am every gauge reads *all of it left*, which is
no information. Pure morning-first reasoning would bury them.

07 resolves it. **The Check-in pushes the day ahead into Telegram at 08:00** —
today's Habits, what is due, what is at risk — and it works with Tailscale
off. The morning is already served, by the more reliable surface. What chat
structurally **cannot** hold is a live gauge, because it has no persistent
surface; 04 D7's `/remaining` is something you must ask for, one message at a
time.

So Today's unique job is not the 7am glance at all. It is **the screen you
open before deciding something, four times a day** — and the gauges take the
fold.

Habits are checked off inline, which conflicts with nothing: 11 D8 already
established inline actions on web surfaces, and LVTM-0009's boundary is about
*multi-turn configuration flows*, not about the web being read-only.

Rejected: merging Habits and due Tasks into one checklist. A missed Habit
costs a streak and forgone XP; a missed Task costs **no XP at all**
(LVTM-0014). Identical checkboxes would hide an asymmetry the whole economy
is built on.

### D10 — A heatmap mark is `satisfied ÷ required` — the XP economy, drawn

The ticket asked *"Habit completions only, or Tasks too? Does a day under a
Limit count?"*, which presumes the mark is a **count of things done**. A
volume heatmap shades darker for ten trivial Tasks — which is precisely the
**trivial-Task farm**
[LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)
was built to kill, rebuilt in pixels where the economy cannot reach it, and
visibly disagreeing with the XP panel two screens away.

The fix was already written. *You can only earn what you could have forgone.*
Applied to a day:

```
mark(day) = satisfied(day) / required(day)

required(day)  = scheduled Habit periods closing that day
               + Allowance periods closing that day
               + dated Tasks due that day
satisfied(day) = those that were met
```

Dateless Task completions and captures earn **no mark**, exactly as they earn
no XP. The heatmap stops being a productivity scoreboard and becomes **the
visual twin of the economy** — one fold, two renderings, and they cannot
disagree.

Six states, and the sixth is the one that matters most:

```
  S  M  T  W  T  F  S      ·  nothing was due
  ·  ■  ▣  ■  □  ■  ·      □  required, none met
  ·  ■  ■  ▤  ■  ▣  ·      ▣  partial
  □  ■  ■  ■  ▤  ■  ·      ■  all satisfied
  ·  ■  ▣  ■  ■  ■  ■      ▤  shielded  (01, 10 D10 — never a completion)
                           ▒  paused    (01 D7)
```

⚠️ **A day with nothing due must never look like a day you failed
everything.** `·` and `□` are different marks. Otherwise a deliberate rest day
reads as a hole in your record — which would punish exactly the behaviour
`Paused` and the weekday-set schedule were designed to protect (01 D5:
*non-scheduled days are not periods*).

Grid orientation follows
[LVTM-0008](../../docs/adr/0008-period-alignment-follows-reconciliation.md)
unchanged: Sunday-first, **7 columns with weeks running downward**, which is
the mobile-native form. The desktop 53-columns-across layout is the one that
breaks on a phone and is simply never built. N-per-week Habits streak in
anchored weeks that do not line up with those columns — the grid is a grid of
**days**, which are unambiguous.

Recorded as
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md).

Rejected: GitHub-style volume. Also rejected: binary perfect-day marks —
4-of-5 would read identically to 0-of-5, and with several commitments live,
perfect days get rare enough that the grid goes dark and stops carrying
information.

### D11 — Global on Growth, per-Area at the foot of the Area page; never switchable

The ticket asked *"per-Area, per-Goal, or global? Or switchable?"* 05 had
already closed the last one: the heatmap is a **kit widget** (05 D5) and 05
D3 binds every widget to its view's scope. A scope **picker inside a widget
is a second navigation system** — its state either escapes the URL, breaking
05 D10, or becomes a parameter that means the same thing as visiting the Area
page, giving one view two routes.

So the only open part is which views get one:

- **Growth** — the global grid, `areas:*`. Your record.
- **Each Area page** — the same widget at that Area's scope, at the
  **bottom**, below Streaks. ⚠️ This inserts one line into 11 D6's enumerated
  order. It is not a reversal: 11 never considered the heatmap because this
  ticket owns it, and 11 D6's reason for the order — **Goals get the fold** —
  is untouched by an addition at the foot.
- **No per-Goal grid.** 11 D3's Goal block already draws each linked Habit's
  streak strip (`▪▪▪▪▪□▪ 14d`), so a grid inside it would draw the same data
  twice in one card. LVTM-0019 dissolves this rather than answering it.

Per-Area matters because *"have I been consistent in Fitness"* is a review
question, 11 D1 made Area pages review surfaces, and the answer existed
nowhere: per-entity streak strips show each Habit alone, never the Area whole.

### D12 — Growth's fold is one merged growth panel; the Level closes the page

09's inventory — windowed figure, window picker, Area breakdown, Lost/Forgone,
Level, coaching note — arrives here as six things wanting a fold. Two are one
thing:

**The windowed XP figure is the Area breakdown's header, not a separate
widget**, because the breakdown needs it as a denominator anyway. One panel
answers *how much, and on what* in a single read — 09 D1's load-bearing
question, and the ticket's own *"78% of my XP this month was Work"*.

```
┌──────────────────────────────┐
│ +1,240  since Jul 30   30d ▾ │   ⚠️ the `since` date is mandatory on
│  Work     47% ████████       │      every window, all-time included
│  Fitness  21% ████           │      (09 D2) — it is what keeps this
│  Personal 18% ███            │      from being the lifetime total
│  Leisure   9% ██             │      LVTM-0012 forbids
│  Career    4% █              │
│  Financial 1% ▏              │
│──────────────────────────────│
│ Lost −180    │  Forgone −940 │   two figures, never merged (09 D4)
│──────────────────────────────│
│ S M T W T F S                │   D10/D11, global
│ · ■ ▣ ■ □ ■ ·                │
│──────────────────────────────│
│ Level 14  ·  next at 16,900  │   a milestone marker, not a bar (09 D3)
│ Coaching · August         ›  │   archive; current month is in chat
└──────────────────────────────┘
```

**⚠️ The coaching note renders as commentary *beside* the folds, never as
the number** — 09 D12's hard constraint, because its figures are *generated,
not folded* and can disagree with them. 07 D6 delivers the current month in
chat; the archive of past notes has nowhere else to live, and it is stored
precisely because it cannot be re-derived.

`AreaShare` (11 D4) is **not** this widget. It renders only where the scope
is exactly one Area and carries a computed rival; this is the cross-Area
presentation of the same fold, which 11 D4 explicitly left here.

Rejected: a Level nameplate on top. 09 D3 made the Level move a handful of
times a year, so it would hold the fold unchanged for months — and an
unwindowed number sitting above a windowed one invites reading it as a total,
which is the single thing LVTM-0012 exists to prevent. Also rejected: heatmap
first, since the per-Area split is the one read available nowhere else now
that D11 has put per-Area grids on the Area pages.

### D13 — Open loops render in full, oldest first

Every dateless Open Task, aged, no truncation. Its job on Today is to make
`Fix the bike · 231d` visible, and a count does not nag.

This is a **different judgement from D5's** rather than the same one applied
twice, and the difference is worth naming: the alert zone holds *failures
with stakes*, so its length is punishment. An undated Task sitting for months
is frequently fine — the length here is **information about your backlog**,
not a verdict on it.

### D14 — The Inbox row never nags, and has no threshold

The ticket asks *"at what count does `Unsorted` start nagging?"* — **never**,
and there is no count.

One quiet row at the foot of the body, always present, always the same
weight, carrying both queues. Urgency is expressed by **escalation, not by
volume**: `Unclassified` escalates to the alert zone at ≥ 1 because it
corrupts data (D4); `Unsorted` never escalates, because 04 D8 called it
**cosmetic** and it fails D4's rule outright — nothing about a misfiled Item
decays.

```
✓ Inbox clear              ›     both zero — 05 D6's `drained` win
Inbox · 6 unsorted         ›     ordinary
Inbox · 60 unsorted        ›     identical weight, by design
⚠ 2 Unclassified           ›     escalated to the zone instead
```

Every tuned number in this repo has been replaced by a structural one — 07's
Pace rate-limit is the `(kind, entity, period_start)` dedupe key rather than a
threshold, 09's anti-gaming is a mirror rather than a daily cap. *"Nag at
20"* is a number someone picked, would need defending forever, and would make
triage feel like an emergency, which is how you learn to ignore it.

**Zero renders as a win, not as absence.** 05 D6 made `drained` a distinct
empty reason and D1 keeps the reward for clearing it visible on the surface
you actually open.

### D15 — The heatmap does not encode a breach; overshoot lives on tap

10 D10 handed over *"a breached day should read differently from a missed
one, since a breach records an overshoot magnitude and a miss does not."*
Refused, for LVTM-0014's own reason: **overshoot is recorded and displayed
but never priced**, so that logging accurately is never punished — and a
distinct darker mark on a permanent record is a display that functions
exactly as a punishment. A user who suspects a breach will draw a worse
square learns to log a smaller number, which is 13 D5's argument on a third
gauge.

Practically, D10 already spends six states on a ~10px square that must stay
legible to a colour-blind reader in both themes. A seventh has to earn its
pixel and does not.

Tapping a cell opens the day — what was due, what was met, and the overshoot
magnitude where there was one, with room to say what it means.

### D16 — Today truncates nothing

D5, D8 and D13 were decided separately and agree, so the agreement is the
rule: **no `+N more` on anything representing an outstanding obligation.**
The page is as long as your commitments are.

The one collapsed thing is `Unclassified`, and it is a **pointer, not a
truncation** — 05 D6 built `/inbox` to hold those rows, and duplicating them
here would give the queue a second home and stop it reading as something that
drains.

This matters most for [06 — UI mockups](./06-ui-mockups.md), which must draw
a page with **no fixed height** and therefore cannot lean on a card grid or a
fixed-viewport dashboard composition.

---

### Dissolved rather than answered

- **"How do six-plus Areas appear on the dashboard?"** — ⚠️ **no Area tiles
  exist anywhere.** Today organises by *entity kind*, Growth by *share*, and
  05 D4 already gave Areas a scrolling hub with `pinned` floating the daily
  ones. The ticket's worry — *"six Areas plus user-added ones can't each get a
  tile forever"* — was a consequence of assuming a tiled dashboard, which no
  decision here produces.
- **Shield pools, best streaks, slip counts.** 07 filed them under "the
  dashboard" because they are facts, not questions. More precisely they are
  facts *about one entity*, and they belong on that entity's row, which 11
  already renders. A cross-Area "shield pools" section is a list of numbers
  with no question attached.
- **Both `Pace` figures.** Allowance Pace rides its gauge row on Today (D8);
  Goal Pace is inside the Goal block by LVTM-0019 (13 D4). Both are *live*
  figures and Growth is review, so 12's question — *"if the dashboard surfaces
  Allowance Pace, does Goal Pace join it"* — has no place to be asked.
- **A per-Goal heatmap** (D11).
- **A heatmap scope switcher** (D11).

### Also settled, following directly from existing rules

- **One page-wide window control on Growth**, defaulting to **30 days** to
  match 09 D2 and 11 D9, and it drives the **heatmap span** too — LVTM-0018,
  since a span is a horizon and never a new widget. At 30d the grid is ~5 rows,
  which is correct rather than broken; 11 D9's per-widget override covers the
  mixed case (`?range=30d&heatmap=1yr`).
- **Today has no range control.** It *is* `window=today`; a range picker on it
  would make it Growth.
- **Routes**, per 05 D10 — every state is a URL:
  `/` Today · `/growth` · `/areas` · `/area/<slug>` · `/inbox`.
- **N parallel requests, not one fat call** (05 D9). Today is ~5 widget
  endpoints and Growth ~5, so an Entry invalidates the gauges alone.
- **Day one is empty and honest.** LVTM-0016 starts the store empty, so on the
  first morning: no alert zone, no gauges, `05 D8`'s **`empty`** reason with a
  create affordance, an Area breakdown **omitted rather than rendered as 0%**
  (11 D10, zero denominator), and a heatmap of `·` — because nothing was due,
  which is true. The first fortnight of 08's dogfood is visibly the act of
  filling these screens.

---

### Schema additions

**None.** Third ticket running.

Every fold reads tables that already exist: `pinned` is on the entity row
(05 D3); the heatmap's `satisfied ÷ required` reads Habit schedules,
Allowance periods, dated Tasks and the completion/Entry logs; the growth
panel is the Ledger rows 02 D10 already stamps with an Area, grouped as 09 D1
specifies; coaching notes are already stored (09 D12). The kit does not grow —
the heatmap was already its widget, and D12's growth panel is 09's inventory
composed, not a new component.

⚠️ **But this ticket found that an existing table is wrong** — see below.

---

### ⚠️ What D10 exposed: the counterfactual is only half-versioned

Specifying `required(day)` forced the question *what was required on a day in
the past*, and the answer is: **whatever the entity's current configuration
says, refolded on every read.**

09 D7 stated the governing principle — *"anything that prices the
counterfactual is versioned, never overwritten"* — and applied it to
`xp_rates` and `entity_weights`. It stopped one field short. Its own formula
is `base × required_completions(period) × weight`: it versioned the
**multiplier** and left the **quantity** mutable.

- 10's schema is `Allowance (area, unit, direction, amount, period, active)`
  — a plain `amount`. Tighten a Cap from 2400 to 2100 and every past period is
  re-judged against a bound that did not exist then: **best streak collapses,
  six months of heatmap redraws as failure, March's forgone XP jumps.**
- A Habit's schedule is likewise a mutable column. Change 3×/week to daily and
  `required_completions` for last March recomputes as 7.

[LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md) makes this
worse rather than better: because no verdict is stored, there is no stored
outcome shielding history — **every past judgement is recomputed against
today's configuration, always.** It is 13's `current_value` exactly — a hard
delete wearing an `UPDATE` — one table over.

The heatmap is what made it visible: you would *watch* your record redraw.

Filed as [15 — Versioning the counterfactual](../shipped/15-versioning-the-counterfactual.md)
rather than patched here, because it needs decisions this ticket does not own
(which fields, whether a streak re-folds historically, and what a schedule
change should do to a run in progress).

---

### Downstream effects on other tickets

- **[06 — UI mockups](./06-ui-mockups.md)** — gains its two largest surfaces
  with a full inventory: **Today** (alert zone, dense gauge rows, habit
  checklist, due list, aged loops, inbox row) and **Growth** (merged growth
  panel, Lost/Forgone pair, heatmap, Level marker, coaching archive), plus the
  three-slot bottom bar. ⚠️ **D16 is the hard part**: both pages have **no
  fixed height** and no truncation anywhere, so a card grid or fixed-viewport
  dashboard composition is unbuildable. The two things most likely to break on
  a phone are unchanged from 09's warning — the window picker and a six-row
  Area breakdown — joined by the heatmap cell, which must carry **six states**
  legibly at ~10px in both themes and to a colour-blind reader.
- **[14 — Check-in stake ranking](./14-checkin-stake-ranking.md)** —
  **untouched, and deliberately not depended on** (D6). Worth knowing that its
  ranking is now the *only* place stake-ranking is load-bearing, since this
  ticket ranks to order rather than to exclude.
- **[15 — Versioning the counterfactual](../shipped/15-versioning-the-counterfactual.md)**
  — new, created by this ticket. ⚠️ It blocks nothing here but is a correctness
  bug in shipped decisions 09 and 10.
- **[05 — View grammar](../shipped/05-view-grammar-and-widget-kit.md)** — D4's
  slots are **filled**: `Today · Growth · Areas`, three, no Inbox slot. Its
  D2 sketch of a `Daily` view resolves into **Today**, and every one of its
  rules survives unchanged — the scope picker rejected in D11 is 05 D3 and D10
  being enforced, not amended.
- **[11 — The six Area views](../shipped/11-area-views-spec.md)** — ⚠️ **D6's
  enumerated order gains one line**: a per-Area heatmap at the **foot**, below
  Streaks (D11). Goals keep the fold. Its D1 handoff of the live-gauge surface
  is discharged by D8.
- **[LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md)** — ⚠️
  **amended** (D7): "and nowhere else" is scoped to surfaces that render the
  Goal block. Its model and every consequence on the Area page are untouched.
- **[10 — Limits & allowances](../shipped/10-limits-and-allowances.md)** — its
  D1 gauge finally has its home and its ordering (D8); its D10 handoff about a
  breached day reading differently is **refused with a reason** (D15); and its
  `amount` column is the subject of ticket 15.
- **[09 — Progression](../shipped/09-progression-xp-levels.md)** — its whole
  growth surface is placed (D12), its coaching-note constraint is honoured,
  and ⚠️ its D7 principle is found to be **under-applied** (ticket 15).
- **[07 — Notifications](../shipped/07-notifications-motivational-nudges.md)** —
  every fact it declined to push now has a named home, and two of its items
  turned out to belong on an **entity** rather than on this surface at all.
- **[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)** —
  its *"metrics from all of them converge"* dashboard is **Growth**, and its
  `Unsorted` count has a permanent, deliberately unescalating home (D14).


---

## ⚠️ Settled since — [16 — Backdating restores the streak but not the XP](./16-backdating-cannot-restore-xp.md)

[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md)'s central
claim — *"one fold, two renderings, unable to disagree"* — was **not true when
written**, and now is. The heatmap re-folded on a backfill and the XP window did
not, because the XP had been booked into an immutable Ledger. That table is
**deleted**
([LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)), so the
mark and the number are now literally the same computation.

Two consequences for the screens this ticket specified:

- ⚠️ **`Growth`'s per-Area XP breakdown re-files when an Area is renamed or
  merged.** This ticket noted the breakdown was *"now possible, since every
  Ledger entry stamps an Area"*; the stamp is gone and the Area is inherited
  live, which **supersedes 02 D10** and is what
  [LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
  requires. It is also what keeps the breakdown summing to 100% after a merge,
  which a stamped id could not.
- **The coaching archive can hold more than one note per month.** A repair to a
  closed period queues a regeneration and **appends**; latest by `created_at` is
  current and the superseded note stays readable, rendered as a version strip
  like any versioned bound.

D10's finding — that specifying `required(day)` exposed a correctness bug — is
now fully discharged across both tickets it spawned: 15 versioned the inputs,
16 folded the output.
