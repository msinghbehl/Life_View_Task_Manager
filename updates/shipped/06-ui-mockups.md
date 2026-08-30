# 06 — UI mockups

Status: shipped
Type: wayfinder:prototype
Assignee: msinghbehl

Blocked by: [05-view-grammar-and-widget-kit](../shipped/05-view-grammar-and-widget-kit.md) ✅, [11-area-views-spec](../shipped/11-area-views-spec.md) ✅, [12-dashboard-and-heatmap](../shipped/12-dashboard-and-heatmap.md) ✅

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

### Settled since this ticket was written — [11 — The six Area views](../shipped/11-area-views-spec.md)

**The brief shrinks and sharpens: there is one Area layout to mock, not six
plus a generic fallback.**
[LVTM-0017](../../docs/adr/0017-every-area-page-is-the-generic-layout.md)
found that no Area earns a bespoke page, superseding 02 D6. ⚠️ 05's warning
to this ticket — *"a visual language that hand-tunes six Area identities and
breaks on the seventh"* — is now **unreachable rather than merely
discouraged**, because there are no six identities to hand-tune. Mock the one
layout and check it reads correctly pointed at Fitness (dense) and at Leisure
(nearly empty).

What this ticket now owes:

- **The Goal block is the hardest thing here.** LVTM-0019 nests up to four
  kinds of child inside one card — a `MeasureChart`, linked Habits, linked
  Allowances, and contributing items badged with their home Area — and it has
  to work on a phone (03 D11). It is also the thing above the fold.
- **The order is fixed and enumerated** (11 D6): a two-line `AreaShare`
  header, then Goals, Streaks, Tasks. There is no Contributing section any
  more; 11 D7 dissolved it into the Goal block.
- **The kit is nine**, not eight — `AreaShare` joins it (11 D4).
- **One Allowance, two renderings.** LVTM-0018 makes the *same* widget a live
  `RemainingGauge` at `window=today` and a `StreakPanel` at `window=30d`.
  Both need drawing, and they must not read as two different features.
- **The today cell is an affordance**, not just a square: it raises the Entry
  sheet (11 D8). It is the only live element on a review page.
- ⚠️ **Every Area is empty on day one** — LVTM-0016 imports nothing, so 11
  D10's empty page (05 D8's `empty` reason plus one create affordance, and
  **no** `0%` share) is the *first* thing anyone sees, not an edge case.
  Mock it as a first-class state.

## Settled since this ticket was written — [12 — Dashboard, Daily view & heatmap](../shipped/12-dashboard-and-heatmap.md)

**Unblocked.** 12 was this ticket's last blocker, so the full inventory now
exists. It also hands over the one constraint most likely to break a chosen
visual direction, so read that first.

### ⚠️ The pages have no fixed height

12 D16 —
[LVTM-0021](../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md)
— settled that **`Today` truncates nothing**: no `+N more` on the alert zone,
the gauges, or the open-loop backlog. So a card grid, a fixed-viewport
dashboard, a bento composition, or anything that assumes a bounded number of
tiles is **unbuildable**. The design has to stay legible at both extremes:

```
a clean Tuesday          a bad March
──────────────           ────────────────────────
3 gauges                 ⚠ 2 Unclassified
2 habits                 6 overdue Goals, listed
1 due task               8 gauges, 2 breached
0 open loops             37 open loops, aged
✓ Inbox clear            Inbox · 60 unsorted
```

Both are the same page. Neither is an error state.

### Two screens, not three, and three bar slots

12 D1 replaced "Daily + Dashboard" with **`Today`** (act) and **`Growth
view`** (review) — [LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md).
The bottom bar is **three** slots: `Today · Growth · Areas`. There is no
`/inbox` slot and no global `+`.

### What to draw

**`Today`**, in this fixed order — an **alert zone** (absent on a good day,
uncapped), then gauges → habits → due today → open loops → the inbox row.

- ⚠️ **The gauge must be a dense row, not a card.** 12 D8 answered "how many
  gauges before it is wallpaper" by changing the *form*: a card is wallpaper
  at four, a row is legible at eight. If your visual direction wants cards,
  this is where it breaks — and the row carries label, bar, number, period
  label and (on multi-day periods) a **Pace** mark.
- The alert zone's **absence is information**. It needs a treatment that reads
  as *nothing is wrong* when it is not there, which is harder than it sounds
  on a page whose top edge then changes.
- The inbox row has three faces: `✓ Inbox clear` (a **win**, per 05 D6),
  an ordinary count, and a large count at **identical weight** — 12 D14
  refuses to let volume change it.

**`Growth view`**, in this fixed order — the merged growth panel (the windowed
XP figure **is** the Area breakdown's header), then the **Lost / Forgone**
pair, the heatmap, the **Level** marker, the coaching-note archive.

- ⚠️ 09's two phone hazards stand: the window picker and a six-row Area
  breakdown.
- The **Level** wants a *milestone marker*, not a progress bar competing for
  attention (09 D3) — and must never read as a lifetime total (LVTM-0012).
- The coaching note renders as **commentary beside** the authoritative
  numbers, never as the number (09 D12).

**The heatmap**, now fully specified by
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md) — and it
is the hardest *visual* problem in this ticket:

- **Six states in a ~10px square**: nothing due · required-but-none-met ·
  partial · all satisfied · shielded · paused. They must be distinguishable
  in **both themes** and to a **colour-blind** reader, which rules out a pure
  single-hue intensity ramp.
- ⚠️ **Nothing-due and none-met must not look alike.** This is the one place
  the heatmap can do real harm: conflating them makes a deliberate rest day
  read as a hole in your record.
- **Sunday-first, 7 columns, weeks running downward** (LVTM-0008). The
  desktop 53-columns-across form is never built.
- It appears twice at two scopes — global on `Growth view`, and at the **foot**
  of every Area page (12 D11, inserting one line into 11 D6's order below
  Streaks). Same component, narrower scope.
- A cell **taps** to a day detail showing what was due, what was met, and any
  overshoot magnitude (12 D15).

### Still yours, untouched

The style direction itself. Nothing in 12 picks one — but note that
**dashboard-by-numbers is now not merely discouraged but structurally
unavailable**, since D16 removes the fixed-height grid it depends on.

---

## Settled since — [16 — Backdating restores the streak but not the XP](../shipped/16-backdating-cannot-restore-xp.md)

16 was the last correctness ticket, so **06 is now the only open ticket on the
map** and the sole remaining blocker of 08 D3's cutover date. It hands three
concrete surfaces to design, none of which existed when this ticket was
written:

- **The correction affordance** is now load-bearing rather than decorative.
  [LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)
  puts the entire weight of the correction/supersede distinction on the UI:
  superseding must be the **default** ordinary edit (*"takes effect tomorrow,
  31 Aug"*), correcting a **separate, quieter action** on the version-history
  strip, and the app must ⚠️ **never infer** which was meant. The
  version-history strip *"is not optional."*
- **The coaching archive holds more than one note per month.** A repair
  regenerates and **appends**; latest by `created_at` is current and the
  superseded note stays readable — a version strip on `Growth`, of the same
  shape as a versioned bound's.
- **The sweep preview gains an XP line.** 05 D7's grouped preview must now show
  the **historical XP re-attributing** with each group, because 16 D5 made a
  sweep able to redraw a year of `AreaShare` and the preview is the only thing
  that shows the blast radius before you commit.

Nothing about the visual direction is constrained by this. The standing
layout constraint is still 12's: ⚠️ **`Today` truncates nothing**, so it has no
fixed height and a card grid is unbuildable.

---

## Resolution — 2026-08-30

Four directions were built as **live prototypes** rather than described, and
read on the phone:
[`prototypes/06-ui-directions.html`](../../prototypes/06-ui-directions.html).
Each renders **the same markup** across Today (clean and bad), the heatmap and
the Area page, because the section order was already fixed by 12 D9 and 11 D6
— so the only thing on the table was voice, marks, type and encoding.

Two of this ticket's stated fears turned out to be answered by decisions that
already existed, and finding that out was most of the value.

### D1 — The direction is **Sodium instrument**, in its **light** theme

Near-neutral ground, a single sodium-amber signal, Archivo with IBM Plex Mono
for every figure. Recorded as
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).

Rejected: **Editorial ledger** (serif at 13px is the weakest thing in an
eight-gauge row), **Swiss instrument** (most legible at density, but the
coldest voice to hand the coaching note and the motivation library to), and
**Ruled notebook** (the most distinctive of the four — and the one whose 54px
margin rule and non-aligning baseline cost real width on a 390px screen).

### D2 — ⚠️ Light is primary, dark is derived — and the inversion was not cosmetic

Sodium was *built* dark-first. Chosen light, it had to be re-solved, and two
tokens failed as a derived secondary: muted ink at **2.94** and the sodium
accent at **3.71** against the light ground. Both carry body-size text — every
period label, age, `since` date, and the Goal percentage.

The rule this leaves: **each theme's palette is solved against its own ground;
the second theme is never an inversion of the first.**

### D3 — ⚠️ The heatmap's "six states in ~10px" constraint does not exist

12 D15 priced a seventh state against a ~10px square. But 12 D10 fixes the grid
at **7 columns, weeks downward**, and on a 390px phone that is not 10px — the
first build rendered it full-bleed at **50px** and it consumed the whole
screen. The grid must be **width-capped** (~236px → ~30px cells), which 12
never stated, and which leaves room beside it for the legend and day detail.

At 30px all six states are comfortable. **12 D15's refusal still stands on its
first reason** — a permanent darker square functions as a punishment and would
teach you to log a smaller number — but its pixel-budget reason is void.

### D4 — All four directions encoded the six states by **shape**, not hue

Not a stylistic convergence: *colour-blind-legible in both themes* removes hue
as a carrier, leaving dot / outline / half / solid / enclosed-core / flat.
Colour rides on top. So **choosing a direction never put the heatmap at risk,
and a later re-skin cannot either** — cell fill is never a state's sole
carrier.

⚠️ In dark, *nothing-due* and *paused* both risk reading as "off"; sodium's
dark theme gives nothing-due a baseline tick. It is the one state that had to
be drawn differently between the two themes.

### Also found by drawing it

- **A gauge name column must fit the name.** `Discretionary` truncated to
  `Discretion…` at 80px, which hides *which* Allowance you are reading —
  strictly worse than a shorter bar. Widened to 104px.
- **The bad March is long but legible.** Seven alerts, eight gauges and 37 aged
  loops with no truncation (12 D16) reads as a page you scroll, not a page
  that broke. The ordering does the work.
- **The Goal block composes.** Chart with a fainter Pace line, linked Habit,
  linked Allowance and a contributing item badged with its home Area, nested in
  one card on a 390px screen — [LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md)
  drawn, and it fits.

### What this ticket did **not** do

It settled the **language** and proved it on four surfaces. The remaining
twelve surfaces are graduated into five tickets, all of which now inherit
LVTM-0028 and are cheap because of it:

- [17 — Forms, sheets & the correction affordance](../backlog/17-forms-sheets-and-corrections.md)
- [18 — Curation surfaces: the queues, the sweep, the library](../backlog/18-curation-surfaces.md)
- [19 — Growth in full](../backlog/19-growth-view-in-full.md)
- [20 — The two Telegram message shapes](../backlog/20-telegram-message-shapes.md)
- [21 — Empty states & the app shell](../backlog/21-empty-states-and-app-shell.md)

⚠️ The prototype is **throwaway and still holds all four directions**, kept as
the evidence for this decision. It is not the component kit — do not extend it.
