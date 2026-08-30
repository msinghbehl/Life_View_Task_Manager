# 27 — Spec: The HTTP API & the view grammar

Status: ready-for-agent
Type: spec
Phase: 6 of 10

Blocked by: [26 — The economy](./26-spec-the-economy-xp-as-a-fold.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *View*, *Scope*, *Widget*,
*Pinned*.
Governing ADRs: [LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md),
[LVTM-0010](../../docs/adr/0010-views-are-scopes-not-stored-layouts.md),
[LVTM-0017](../../docs/adr/0017-every-area-page-is-the-generic-layout.md),
[LVTM-0018](../../docs/adr/0018-the-window-is-the-mode-switch.md),
[LVTM-0019](../../docs/adr/0019-a-goal-absorbs-what-serves-it.md).

## Problem Statement

*"A view is a saved question"* was established early and was mechanically
empty — nothing said what was actually **stored**. The obvious answer, a saved
layout of widget ids, fails a requirement the product has from day one: Areas
are user-extensible, so **Area #7 must arrive with a working page and no
configuration**. A stored widget list means a new Area gets an empty shell and
a setup chore.

Two more problems ride on it:

- **`[]` cannot say why.** An empty list from an Area with nothing in it, an
  Area that was retired, and a fetch that failed are three different facts and
  one response body.
- **A widget multiplying per time horizon doubles the kit.** If "the gauge"
  and "the streak panel" are different components for the same Allowance, every
  future widget arrives twice.

## Solution

⚠️ **A view stores one axis pinned and nothing else** (LVTM-0010) — no widget
list, no widget order, no ids. Every widget **resolves itself from the scope**.
Build the JSON API as **one endpoint per widget type**, so the backend stays
ignorant of layout, and make every list response state **why** it is empty.

## User Stories

1. As the single user, I want adding an Area to give me a working page
   immediately, so that extending my taxonomy costs no configuration.
2. As the single user, I want the same page component for Fitness and for an
   Area I invent later, so that every improvement reaches both.
3. As the single user, I want a view to be a question over my data, so that
   nothing is ever tagged with a view's name.
4. As the single user, I want any view addressable as a URL, so that an ad-hoc
   question is a real thing I can bookmark.
5. As the single user, I want saving a view to be naming the URL I am already
   looking at, so that "save" is not a separate authoring mode.
6. As the single user, I want a view to span several Areas, so that I can ask
   cross-cutting questions.
7. As the single user, I want the same Allowance to be a live gauge today and
   a streak over 30 days, so that a time horizon is a control rather than a
   second widget.
8. As the single user, I want widgets to carry their own window, so that one
   page can show today's due Tasks and my dateless Open Loops at once.
9. As the single user, I want to pin an Allowance and have it sort first
   everywhere, so that one toggle holds across every page it appears on.
10. As the single user, I want unpinned things in computed urgency order, so
    that breached things surface without my curating a list.
11. As the single user, I want an empty page to tell me *why* it is empty, so
    that "nothing here" and "something is broken" never look the same.
12. As the single user, I want a drained queue to read as a **win**, so that
    success does not look like a page that failed to load.
13. As the single user, I want an unreachable app to name **Tailscale**, so
    that the failure points at its own one-toggle fix.
14. As the single user, I want retiring an Area to re-point any saved view that
    referenced it, so that I cannot be left with a view pointing at something
    dead.
15. As the single user, I want a **Goal** to absorb its linked Habits and
    Allowances into its own block, so that one subject does not render as three
    separate widgets on one page.
16. As the single user, I want that absorption to be per-page, so that linking
    a Habit to a Goal does not make it vanish from **Today**.
17. As the single user, I want logging an Entry to refresh only the gauges, so
    that the whole page does not flicker for one write.
18. As the single user, I want no login screen, so that the app opens instantly
    on my phone.

## Implementation Decisions

### What a view stores

- ⚠️ **A scope, and nothing else.** No widget list, no order, no ids
  (LVTM-0010).
- **Scope = the one axis a view pins** — a set of **Areas**, or all of them.
- **Only user-built views are rows in a table.** ⚠️ **An area view is a route
  derived from its Area row**, which is what makes a new Area yield a populated
  page for free — and it is *the same page* the six seeded Areas get, since
  none of them earns a hand-written one (LVTM-0017).
- **Two kinds of view are one grammar with a different axis pinned**: an
  **area view** fixes `areas` and lets each widget choose its time; a **time
  view** (Today, Growth) leaves `areas` open and lets each widget fix its own
  time.
- **The test that settles new proposals:** if something wants to live on a view
  row, it almost always belongs on the **entity** row instead. That is where
  `pinned` went.

### Widgets

Nine, and the list is closed for this phase:

| Widget | Reads |
|---|---|
| `FilteredList` | Items matching scope + status + window + sort |
| `RemainingGauge` | An Allowance's live **Remaining**, plus **Pace** on multi-day periods |
| `StreakPanel` | ⚠️ **One component for Habits *and* Allowances**, since both streak over period outcomes |
| `GoalProgress` | A Goal's ladder result, and the block it absorbs |
| `MeasureChart` | A Measured Goal's Reading series |
| `Heatmap` | Marks over a date range |
| `ProgressionBadge` | The Level marker |
| `QueueCount` | Unclassified and Unsorted counts |
| `AreaShare` | ⚠️ Renders **only** where the scope is exactly one Area |

- **A widget carries its own `{type, status, window, sort}`** and asks its
  scope for everything matching — *"every Allowance in this Area"* — rather
  than being told which rows to show.
- ⚠️ **A widget never multiplies for a time horizon** (LVTM-0018): the same
  Allowance is a `RemainingGauge` at `window=today` and a `StreakPanel` at
  `window=30d`. A range may be page-wide because it decides *how far back a
  widget looks*, not *which entities appear*.
- **`Open Loop` needs no component** — it is one `FilteredList` widget.
- **Logging an Entry is a sheet raised from a gauge**, not a widget: backdating
  and correction need a form. Where there is no gauge, it is raised from the
  **today cell** of the streak — the one square whose outcome is still
  undecided.

### API shape

- ⚠️ **One endpoint per widget type.** This keeps the backend ignorant of
  layout and lets an **Entry write invalidate the gauges alone** rather than
  the page.
- **The URL carries the whole question**, so a view is bookmarkable and an
  unsaved ad-hoc question is a real thing. ⚠️ *A state that cannot be expressed
  as a URL is not really saved.*
- **Server state via TanStack Query on the client** (phase 7). ⚠️ **Do not
  mirror streaks, `Remaining` or XP into a client store** — they are folds, and
  a second copy is the same mistake the ledger was.
- **No authentication, anywhere** (LVTM-0005). Zero public ports means there
  is no login endpoint, no session, no token. Do not build a stub.
- **FastAPI serves the JSON API and the built static frontend** from one
  process.

### Empty states

⚠️ **Every list response says why it is empty.** Four states, never one:

```
empty-and-correct     nothing here, and that is fine
empty-and-complete    ⚠️ a WIN — e.g. a drained Inbox
empty-and-broken      a genuine fetch failure; carries a Fix action
unreachable           ⚠️ must name TAILSCALE, with Retry
```

- `[]` alone cannot distinguish an Area with nothing in it from a view asking
  about a retired one.
- **Unreachable is routine rather than a crash** behind LVTM-0005, and must
  **name Tailscale rather than blame the server** — it is the failure that
  points at its own one-toggle fix.

### Composition and integrity

- **A Goal absorbs what serves it** (LVTM-0019): its chart, its linked Habits
  and Allowances and its contributing items resolve **inside its block**, so
  the standalone streaks section holds only what serves no Goal.
- ⚠️ **That is a per-surface composition rule, not a global visibility rule.**
  Read globally it empties Today — the gym Habit and the calorie Cap both link
  to a weight Goal, which would make *linking* a punishment. A surface
  rendering no Goal block has nothing to absorb into.
- **An area view shows what is tagged with that Area, plus what is linked to a
  Goal tagged with that Area**, the latter rendered inside that Goal's block
  and **badged with its home Area**. This is how one thing reaches two Areas
  without a second tag.
- ⚠️ **Retiring or merging an Area re-points every saved view referencing it,
  in the same transaction that re-tags the rows**, so a saved view can never be
  left pointing at something dead.
- **`pinned` lives on the Allowance, Habit, Goal or Area row** — never on a
  view. Unpinned things follow a **computed urgency order**: breached first,
  then nearest to bound.

## Testing Decisions

**What makes a good test here:** it calls an endpoint against a real temporary
SQLite database seeded through the phase 2–5 domain functions, and asserts the
response body — status, ordering, and the empty *reason*. This is the
**primary seam**: it covers `core`, the hand-written SQL and serialization in
one pass, which matters because no ORM is protecting the SQL layer.

- ⚠️ **The Area #7 test, and the reason the grammar exists:** create a brand
  new Area, create nothing else, and assert its route returns a **populated,
  correctly-structured page** with zero configuration writes. Then assert **no
  widget list was persisted anywhere**.
- **Empty reasons** — all four states reachable and distinguishable in the
  response body; ⚠️ a drained inbox returns `empty-and-complete`, not
  `empty-and-correct`; an unreachable response names Tailscale.
- **Window as mode switch** — the same Allowance id returns a gauge shape at
  `window=today` and a streak shape at `window=30d`, from **one** widget type
  each, with no second entity involved.
- **Scope resolution** — a single-Area scope, a multi-Area scope, and
  all-Areas; `AreaShare` renders only in the single-Area case and is absent
  otherwise.
- **Goal absorption** — on an area view, a linked Habit renders **inside** the
  Goal block and not in the standalone section; ⚠️ on a surface with no Goal
  block, the same Habit renders normally. Both asserted, because the global
  reading of this rule is a real bug that was caught in spec.
- **Referential integrity** — retire an Area and assert every saved view
  referencing it was re-pointed **in the same transaction**; assert no view is
  left dangling.
- **Pinning** — pinning an entity moves it first on *every* surface it appears
  on, from one write; unpinned ordering is breached-first then nearest-to-bound.
- **URL round-trip** — every view state serializes to a URL and rehydrates from
  it identically.
- **Invalidation** — an Entry write invalidates gauge endpoints and ⚠️ **not**
  unrelated ones.
- **No auth** — assert no authentication middleware, session or login route
  exists.

**Prior art:** none for HTTP — this phase establishes the API test layout that
phases 7 and 8 cite. Domain fixtures come from phases 3–5 unchanged.

## Validation gate

Phase 7 does not start until all hold:

- [ ] ⚠️ A newly created Area returns a populated page with zero configuration.
- [ ] No widget list, order or id is persisted anywhere.
- [ ] All four empty reasons are returned correctly and distinguishably.
- [ ] One widget type serves both windows for the same entity.
- [ ] Goal absorption is per-surface, proven in both directions.
- [ ] Area retire re-points saved views transactionally.
- [ ] An Entry write invalidates gauges only.
- [ ] No auth code exists.

## Out of Scope

- **Any rendering.** No components, no CSS, no layout — phase 7.
- **The `/inbox` screen.** ⚠️ Note the API-level rule that belongs here:
  `Unsorted` **gets no scope value**, which is what stops it becoming
  selectable as an Area anywhere in the UI.
- **The service worker and offline cache** — phase 7.
- **The bot's endpoints** — phase 8 writes through the same `core`, not
  through this API.
- **Adding widgets.** The nine are closed for this phase; a tenth is a
  decision, not an implementation detail.

## Further Notes

⚠️ **The `Inbox` is deliberately not a view.** It has no scope, which is
precisely what stops `Unsorted` from acquiring a route and a permanent
identity — the mechanism by which Task_IQ's `Other` became a junk drawer. It
therefore gets no bottom-bar slot either. Keep it outside the grammar even
though it would fit inside it.

The design property worth protecting through every later change: **the backend
does not know what a page looks like.** It answers nine questions about a
scope. Any pressure to add a "page config" endpoint, a layout table, or a
per-view widget ordering is pressure to reopen LVTM-0010 — and the cost is
paid by Area #7, which quietly stops working.
