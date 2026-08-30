# 06 — UI mockups

Status: ready-for-human
Type: wayfinder:prototype

Blocked by: [05-view-grammar-and-widget-kit](../shipped/05-view-grammar-and-widget-kit.md) ✅, [11-area-views-spec](./11-area-views-spec.md), [12-dashboard-and-heatmap](./12-dashboard-and-heatmap.md)

## Question

Produce mockups (via `/prototype`) for each view specified in the three
view-spec tickets, in a specific, intentional visual design direction — per
the anti-template design-quality standard, avoid a generic
dashboard-by-numbers look (sidebar + cards + charts with no point of
view).

What style direction fits this product (e.g. editorial/motivational,
dark-luxury discipline-tracker feel, bento-style dashboard)? A style
direction needs to be picked before/during the prototyping session, not
left to default.

Note from [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md):
the design has to survive **user-added Areas and user-built views**
(D5/D6). A visual language that hand-tunes six Area identities and breaks
on the seventh is the wrong answer — the six bespoke pages can be
distinctive, but the generic layout needs to look deliberate too, not like
a fallback.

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

Two surfaces the mockups must now cover, both created by 04:

- **A prefilled create-Habit / create-Goal form, reachable by deep link**
  (04 D12). `promote 7 habit` in Telegram creates *nothing* — it replies
  with a link, and the source Item flips to `Promoted` only when the form
  is submitted. So the form must accept a `?from=<item id>`-style prefill,
  and must be usable **on a phone, arriving cold from a chat** — no
  surrounding navigation context, thumb-reachable, one screen if possible.
  This is the mockup with the hardest constraint in the set.
- **A second drainable queue on the dashboard.** Beside the `Unsorted`
  count (02 D7) sits an **Unclassified** count (04 D8) — raw text held
  after the classifier failed outright. They are siblings worth designing
  as a pair: *Unsorted* means we know what it is but not where it goes;
  *Unclassified* means we do not yet know what it is. Both must look like
  queues that drain, not badges that live there.

Also relevant:

- **The web UI is where configuration lives**
  ([LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md)) —
  bounds, units, periods, schedules, Area management, bulk re-tag sweeps.
  That is a real weight of forms landing on these mockups, and it is
  deliberate: the bot deliberately does *not* build chat flows for them.
- **Single-item Area correction is no longer web-exclusive** (04 D6
  narrowing 02 D8), but **bulk re-tag sweeps and Unsorted triage are** —
  those need a list surface, which is the argument that kept them here.
- **The offline gap is partly floored.** 04 D7 keeps a text path alive with
  Tailscale off (write receipts carry the resulting gauge; `/remaining`
  exists). How much *more* is worth a service-worker cache is still this
  ticket's graduation, but the floor is no longer zero.

## Settled since this ticket was written — [05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)

Still blocked by 11 and 12, but 05 supplies the **component inventory** to
mock and sharpens this ticket's own warning.

### The inventory

- **Eight widgets** — `FilteredList`, `RemainingGauge` (Cap *and* Floor, four
  states: under, at, breached-and-still-counting, shielded-with-overshoot-shown;
  Pace line only on multi-day periods), `StreakPanel`, `GoalProgress`,
  `MeasureChart` (added by [13](../shipped/13-measured-goal-reading-log.md) D6
  — see the section at the foot of this ticket), `Heatmap` (Sunday-first),
  `ProgressionBadge`, `QueueCount`.
- **A `LogEntry` sheet** raised from a gauge — supports backdating and
  correction (10 D7), so it is a form, not a tile.
- **Bottom bar + Areas hub** (05 D4), with pinned Areas floated.
- **`/inbox`** (05 D6) — two queues, Unclassified above Unsorted.
- **The grouped sweep preview** (05 D7) — collapsed groups by source Area
  with counts, expandable, one Apply.
- **Four empty/failure states** (05 D8), which must be visibly different from
  each other: empty-and-correct, empty-and-complete (**a win**),
  empty-and-broken (**with a Fix action**), and unreachable (**naming
  Tailscale**, with Retry).

### ⚠️ Design the generic layout first

This ticket already warned against "a visual language that hand-tunes six
Area identities and breaks on the seventh". 05 D1/D5 make that sharper than
when it was written: the generic layout is now the **default path**, not a
fallback. Every user-added Area gets it, every user-built view gets it, and
05 D5's self-configuring rule means it is a fully populated page rather than
a degraded one.

So mock the generic layout as a first-class design, then treat the six
bespoke pages as **departures from it**. Mocking six bespoke pages and
deriving a generic one by subtraction will produce exactly the fallback look
the ticket set out to avoid.

### Two states worth mocking that are easy to forget

- **A brand-new Area**, one minute old — populated layout, every section
  empty, omitted per 05 D5. Does a page that renders two of seven sections
  still look designed?
- **The drained Inbox.** It is the state you should see most often, and it is
  a success. It should not look like a page that failed to load.

## Settled since this ticket was written — [13 — Measured Goals](../shipped/13-measured-goal-reading-log.md)

**The component inventory above is now eight, not seven.** 13 D6 added
**`MeasureChart`** — the only widget in the kit that plots a series, and
therefore the only one whose states differ *visually* rather than only in
copy. Three things are its job to draw, and none of them exist elsewhere:

- **The Pace line** (13 D4) — where you would need to be, on a Dated Goal.
  Two series on one chart, and the more important one is the *fainter* one.
- **A clamped bar with an unclamped number** (13 D7). Progress may exceed
  100%: losing 25 lbs against a 20 lb target is a fact worth showing, and the
  bar cannot show it.
- **The near-empty state**, which is smaller than 05 D8 implied. A measured
  Goal's series begins at `(start_date, start_value)`, so the *first* reading
  already draws a two-point line. Genuine emptiness is only "no readings at
  all" on a Goal created this morning — empty-and-correct, never broken.

Also worth mocking: **reaching the target is a prompt, not a state change**
(13 D7). "You hit 180 — mark it Achieved?" is the celebration moment in this
product, and it is the one screen where getting the tone right matters more
than getting the density right.

### Settled since this ticket was written — [09 — Progression system](../shipped/09-progression-xp-levels.md)

New surfaces to mock, all of them mobile-first problems before they are
desktop ones:

- **The growth panel** — a windowed XP figure with its `since` date, a window
  picker (30d / 6mo / 1yr / all), and a six-row **Area breakdown**. The
  picker and a six-row breakdown are the two things most likely to break on a
  phone screen, and they sit together.
- **Lost / Forgone** — two related negative figures shown side by side
  without reading as one number doubled.
- **The coaching note** — a block of model-written prose that must be
  visually subordinate to the folded figures beside it (09 D12), which is a
  design problem, not a copy one.
- **The Level** — unwindowed, rarely-changing, never falling. It is a
  milestone marker, not a progress bar, and mocking it as a filling bar would
  misrepresent what it does.

Nothing here adds a widget *type* to 05's kit — these are dashboard surfaces
resolving from scope like everything else.

## Settled since this ticket was written — [07 — Notifications](../shipped/07-notifications-motivational-nudges.md)

07 hands this ticket **two surfaces it did not know it had**, plus one hard
layout constraint.

- ⚠️ **Two of them are Telegram messages, not web screens** — the
  **Check-in** and the **Last Call**. They are still designed artifacts and
  they are the *most-read* surface in the product (the web UI needs
  Tailscale; the chat does not), so they need mockups even though nothing
  about them is HTML. What is designable: ordering, what a fact line looks
  like next to a question, how three questions plus a `+N more →` plus a
  quote plus a day-ahead line read on a phone without becoming a wall.
- **The three-question cap is a layout constraint, not a suggestion**
  ([LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)). The whole
  Check-in must be answerable on one phone screen. If the mockup needs
  scrolling to reach the buttons, the design is wrong, not the cap.
- **On the 1st, the Check-in carries the monthly coaching note in full**
  (07 D6) and drops that day's quote. That is a genuinely different message
  shape — prose where questions usually are — and it is the one Check-in
  most likely to be read slowly.
- **A new web screen: the Motivation library** (07 D4). Manage quotes and
  clips — retire, edit, re-tag, and see what has been shown recently.
  Adding is capture (you send it to the bot), so this screen is curation
  only, per [LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md).
  Note clips are stored as Telegram `file_id`s, so the screen must render a
  library of things it **cannot preview locally** — a real design problem
  worth solving deliberately rather than discovering late.
- **`+N more →` lands on `/inbox`**, which this ticket already owns. It is
  now a destination reached from a push several times a week, not just a
  place you visit — so it carries more traffic than 05 assumed.

Unchanged: the offline gap this ticket was to help size is **narrower than
it was**. Because a push is a question and Telegram survives Tailscale being
off, the day ahead, at-risk streaks, Pace warnings and the coaching note now
arrive without any view being reachable. What is still unreachable is
*browsing* — history, charts, the heatmap. Size the cache against that,
not against everything.
