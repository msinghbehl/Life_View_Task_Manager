# 11 — The six Area views

Status: ready-for-human
Type: wayfinder:grilling

Blocked by: [05-view-grammar-and-widget-kit](./05-view-grammar-and-widget-kit.md), [10-limits-and-allowances](../shipped/10-limits-and-allowances.md) ✅

## Question

For each of the six bespoke Area views, what does it show and what can you
do there?

[02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
D6 made these **hand-designed pages, not generated ones** — each gets
Area-specific widgets beyond the shared kit. This is the ticket the user
explicitly asked for a proper session on: *"I want to ensure we do a
proper session for all the bespoke ones to understand how I want all the
defined views to be built."*

Ordered by how much of the daily loop they carry:

- **Fitness** — training, food, sleep, medical. Expect the calorie
  Limit gauge and workout streaks to dominate.
- **Financial** — bills, saving, investing, spend. Expect the
  discretionary-spend Limit gauge and money Goals.
- **Work** — current job. Obligation-heavy, deadline-driven.
- **Career** — learning, side projects, networking, applications. The
  Area that exists specifically because it loses to Work by default
  (02 D2) — so what does this view do to make that loss *visible*?
- **Personal** — chores, admin, errands, relationships.
- **Leisure** — entertainment, screen time, hobbies. The only Area whose
  primary widget is a *ceiling* rather than a floor.

### What each view's spec has to answer

- Which widgets from the kit, in what arrangement, and what's above the
  fold.
- What's **Area-specific** — the thing that makes this a bespoke page
  rather than the generic layout pointed at one Area. If an Area has no
  such thing, say so; it may not deserve a bespoke page.
- How the **contributing** group renders (02 D4) — items tagged elsewhere
  that serve a Goal in this Area. Visually subordinate to the main list,
  but present.
- What you can *do* from here, not just see: complete, log, re-tag, add.
- What it looks like when the Area is quiet.

### Notes

- `Leisure` will be near-empty at launch — nothing migrates into it
  (02 D9). Design for that.
- These are specs, not visuals. [06 — UI mockups](./06-ui-mockups.md)
  turns them into designs.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

Unblocked. The **Remaining gauge** is the primary widget on **Fitness**
(calorie Cap, protein/sleep Floors), **Financial** (frivolous-spend Cap) and
**Leisure** (screen-time Cap) — the Area that exists because of this feature.

Two specifics fall out: an Allowance carries exactly one **Area** (02 D1),
but 10 D8's many-to-many Entries mean one Entry can feed gauges in two
different Areas, so an Area view must be clear it is showing *this Area's*
Allowance rather than the whole spend. And Allowances link to Goals but do
**not** move the progress percentage (10 D11) — they show as *what serves
it*, like Habits.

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
