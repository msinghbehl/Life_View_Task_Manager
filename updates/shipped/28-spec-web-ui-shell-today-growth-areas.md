# 28 — Spec: The web UI — shell, Today, Growth, Areas, forms & curation

Status: ready-for-agent
Type: spec
Phase: 7 of 10

Blocked by: [27 — The HTTP API & view grammar](./27-spec-http-api-and-view-grammar.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Today*, *Growth view*, *Alert
zone*, *Inbox*, *Sweep*, *Mark*, *Supersede*, *Correction*.
Governing ADRs: [LVTM-0017](../../docs/adr/0017-every-area-page-is-the-generic-layout.md),
[LVTM-0020](../../docs/adr/0020-today-acts-growth-reviews.md),
[LVTM-0021](../../docs/adr/0021-the-alert-zone-admits-what-nothing-re-announces.md),
[LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md),
[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md),
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).

⚠️ **Six live prototypes already exist and are the visual source of truth** —
[prototypes/](../../prototypes/). Build against them; they encode decisions
prose cannot.

## Problem Statement

The predecessor's real strength was phone-native zero-friction visibility: a
Google Sheet you could open anywhere. Replacing it with a web app behind
Tailscale pays that off only if the app is genuinely better on a phone — and
a generic dashboard of cards and charts would be worse, not better.

Three specific traps:

- **"Dashboard" was one word doing two jobs.** Asking "Daily view or
  dashboard — one screen or two?" framed the question as *time horizon*, and
  every other layout question hung off that wrong axis.
- **Superseding and correcting are indistinguishable at the point of use.**
  The entire weight of that distinction lands on the UI, and the app must never
  infer which was meant.
- **A page rendering two of seven sections must still look designed**, because
  on day one every Area is empty and nothing is imported.

## Solution

Two cross-Area screens split by **purpose, not time horizon** — `Today` acts,
`Growth` reviews (LVTM-0020) — plus one Area page component serving all Areas,
`/inbox` outside the grammar, the config forms, and the curation surfaces. All
in **Sodium instrument, light-first** (LVTM-0028).

## User Stories

1. As the single user, I want a home screen where I **act**, so that the
   morning has one place to look.
2. As the single user, I want a separate screen where I **review**, so that
   reflection does not clutter action.
3. As the single user, I want exactly three slots in the bottom bar, so that
   navigation never grows as I add Areas.
4. As the single user, I want **Today** fixed at today with no range control,
   so that it cannot quietly become the review screen.
5. As the single user, I want Today's order fixed and never reordering, so
   that muscle memory works.
6. As the single user, I want live gauges first on Today, so that the one
   thing chat cannot hold leads the screen.
7. As the single user, I want Today to **truncate nothing**, so that I never
   wonder what was hidden.
8. As the single user, I want an **Alert zone** that is *absent on a good day*,
   so that its presence means something.
9. As the single user, I want only persistent, decaying conditions in it, so
   that it does not become a second inbox.
10. As the single user, I want the alert zone uncapped, so that an aging
    Overdue Goal cannot fall off the screen.
11. As the single user, I want a **Growth** figure that is also the per-Area
    breakdown's header, so that the breakdown has its denominator in place.
12. As the single user, I want the **`since` date on every window**, so that no
    figure can be misread as a lifetime total.
13. As the single user, I want **Lost** and **Forgone** side by side, so that
    they never read as one number doubled.
14. As the single user, I want the **Level** as a milestone marker rather than
    a progress bar, so that it is not misrepresented as something to fill.
15. As the single user, I want a heatmap whose six states are distinguishable,
    so that a rest day never looks like a failure.
16. As the single user, I want the coaching note beside the numbers rather than
    as the numbers, so that generated prose never impersonates a fold.
17. As the single user, I want to read a superseded coaching note, so that
    history stays readable after a repair regenerates it.
18. As the single user, I want every Area to render through one page, so that
    an Area I add next year is as good as Fitness.
19. As the single user, I want the Areas hub to scroll with pinned Areas
    floated, so that fifteen Areas do not need fifteen nav slots.
20. As the single user, I want `/inbox` to hold everything awaiting my answer,
    so that there is one place things drain to.
21. As the single user, I want **Unclassified above Unsorted**, so that the
    more urgent queue is answered first.
22. As the single user, I want a drained inbox to read as a **win**, so that
    success does not look like a broken page.
23. As the single user, I want to create a Habit or Goal from a chat link on my
    phone, so that promoting from capture is one tap and one screen.
24. As the single user, I want that form to warn me that direction, period and
    schedule kind are permanent, so that I do not silently cost myself an
    entity.
25. As the single user, I want to log an Entry from a sheet raised off a gauge,
    so that logging happens where I noticed the number.
26. As the single user, I want to backdate an Entry, so that yesterday's
    forgotten lunch is recordable.
27. As the single user, I want **superseding** to be the default edit and to
    tell me it takes effect tomorrow, so that ordinary retuning is safe.
28. As the single user, I want **correcting** to be a separate, quieter action,
    so that claiming the past was wrong is deliberate.
29. As the single user, I want a version-history strip, so that I can see what
    a bound has been and reach the correction from there.
30. As the single user, I want the **Sweep** previewed grouped by source Area,
    so that I see the blast radius before overwriting correct data.
31. As the single user, I want the sweep preview to show the **XP moving**, so
    that re-attributing a year of history is not invisible.
32. As the single user, I want the sweep to undo as one batch, so that a
    regretted sweep is one action to reverse.
33. As the single user, I want a motivation library I can curate, so that
    retiring a stale quote is possible.
34. As the single user, I want **Today** to work offline, so that the screen I
    check most survives Tailscale being off.
35. As the single user, I want **Add to Home Screen**, so that the app launches
    chrome-free like a real app.
36. As the single user, I want the four empty and failure states visibly
    different, so that broken and complete never look alike.

## Implementation Decisions

### Visual language

- ⚠️ **Sodium instrument, light-first** (LVTM-0028): a near-neutral ground, a
  **single sodium-amber signal**, **Archivo** with **IBM Plex Mono for every
  figure**.
- ⚠️ **Each theme's palette is solved against its own ground, never inverted.**
- ⚠️ **The six heatmap states are encoded by shape, not hue**, which makes them
  immune to a re-skin and readable in greyscale.
- ⚠️ **The heatmap grid must be width-capped.** An earlier "~10px square"
  premise is **void** — 7 columns on a phone is a ~30px cell.
- `--bad` is reserved for a domain breach **and** any real technical failure.
  ⚠️ **Unreachable is deliberately calmer** — a neutral zone, never `--bad` —
  since it names its own one-toggle fix rather than describing an error.
- **Mobile-first is a hard constraint, not a preference.** Design for a phone
  screen and expand to the Mac.
- Per the workspace design-quality standard: ⚠️ **no generic
  dashboard-by-numbers layout** — sidebar + cards + charts with no point of
  view is explicitly the thing to avoid.

### Navigation

- ⚠️ **Exactly three bottom-bar slots: `Today · Growth · Areas`.** The bar
  **never grows** (LVTM-0020).
- ⚠️ **No `/inbox` slot** — it is reached from Today's inbox row and from a
  Check-in's `+N more →`.
- **The Areas hub** sits behind the third slot: a scrolling hub with `pinned`
  Areas floated, absorbing Area #15 and saved view #9.

### Today — where you act

- **Fixed at `window=today`**, so it has **no range control**. ⚠️ A range
  picker on it would make it Growth.
- ⚠️ **Fixed order, never reorders:** `gauges → habits → due today → open
  loops → inbox row`. Gauges take the fold because the Check-in already pushes
  the morning through chat, while **a live gauge is the one thing chat cannot
  hold**.
- ⚠️ **Truncates nothing** (LVTM-0021).
- **The Alert zone** — a strip above the fixed body, ⚠️ **absent on a good
  day**, admitting anything passing one rule: *a persistent, decaying condition
  that nothing will re-announce*. Exactly two things qualify:
  **Unclassified ≥ 1**, and **Overdue Goals** (ordered slips-exhausted-first,
  then longest-overdue). **Uncapped.**
  ⚠️ A **Breach** is excluded — its own Receipt already announced it and it
  does not decay. `Unsorted` is excluded — nothing about it decays.

### Growth — where you review

Order fixed: **merged growth panel → Lost/Forgone → heatmap → Level → coaching
archive.**

- ⚠️ **The windowed XP figure *is* the Area breakdown's header**, not a
  separate widget — the breakdown needs it as a denominator.
- **Window picker**: 30d / 6mo / 1yr / all. ⚠️ **The `since` date is mandatory
  on every window, all-time included** — it is what stops the figure reading as
  the lifetime total LVTM-0012 forbids.
- ⚠️ **Lost and Forgone side by side, and they must not read as one number
  doubled.**
- ⚠️ **The Level is a milestone marker, not a progress bar.** A filling bar
  misrepresents what it does, and an unwindowed number above a windowed one
  invites reading it as a total.
- **Coaching archive** — ⚠️ commentary **beside** the folded numbers, never as
  the number; visually subordinate is a design problem, not a copy one.
  ⚠️ **More than one note per month is possible**: a repair appends, latest by
  `created_at` is current, and the superseded note stays readable — a version
  strip of the same shape as a bound's.

### Area pages

- ⚠️ **One component for every Area** (LVTM-0017). There are **no bespoke
  pages**; `Fitness` and Area #7 are the same page pointed at different scopes.
- **A review surface** — the live "how much am I still allowed today" gauge
  belongs to Today and the bot, which answer it faster.
- ⚠️ **A page rendering two of seven sections must still look designed** —
  check this explicitly against day one, when every Area is empty.

### `/inbox`

- Holds the **Unclassified** and **Unsorted** capture queues, ⚠️ **Unclassified
  above Unsorted** (a held row might be an Entry making a gauge under-count, or
  a Completion whose streak breaks at midnight; Unsorted is cosmetic), **plus**
  the Check-in questions that lost the cap-of-three cut.
- ⚠️ **Both must read as queues that drain, never as badges that live there.**
- ⚠️ **The drained inbox is the state you should see most often, and it is a
  win.** It must not look like a page that failed to load.
- ⚠️ **Never give `Unsorted` a route.**

### Forms and the correction affordance

- **The deep-linked create form** is the hardest constraint in the set: it
  accepts `?from=<item id>`, arrives **cold from a chat with no surrounding
  navigation**, and must be thumb-reachable on a phone in one screen if
  possible.
  ⚠️ **Yet `direction`, `period` and `schedule_kind` are not editable after
  creation** — archive and create anew — so this form is the *only* place they
  are ever set, and getting them wrong costs an entity. That argues for more
  friction here than anywhere else, which fights the one-screen constraint.
  **That tension is the design problem; resolve it deliberately.**
- **The `LogEntry` sheet** — raised from a gauge row on Today and from the
  **today cell** on an Area page. Supports **backdating**. A form, not a tile.
- **Supersede vs correct** — ⚠️ superseding is the **default** ordinary edit,
  labelled with its effect (*"takes effect tomorrow, 31 Aug"*); **correcting is
  a separate, quieter action** reached from the version-history strip.
  ⚠️ **The app must never infer which was meant from the size of the change.**
  ⚠️ **A backfill must never be presented as costing anything.**

### Curation

- **The Sweep preview** — the one operation that overwrites correctly-classified
  data. Collapsed groups by **source** Area with counts, expandable, opted out
  per group, **one Apply**, **undo as one batch**.
  ⚠️ **It needs an XP line**: a sweep can redraw a year of `AreaShare`, and
  since there is no Ledger the fold simply re-reads. The preview is the **only**
  thing that shows the blast radius before you commit.
- **The Motivation library** — curation only; adding is capture. Retire, edit,
  re-tag, and see what has been shown recently (folded from the shown log,
  ⚠️ never a stored `seen` flag).
  ⚠️ **Clips are stored as Telegram `file_id`s**, so this screen renders a
  library of things it **cannot preview locally**. Solve that deliberately.

### App shell and offline

- Runs under real HTTPS via `tailscale serve`, so **Add to Home Screen** works
  and the app launches chrome-free. **A manifest and icon set are in scope.**
- ⚠️ **There is no login screen to design.** Zero public ports means no
  authentication anywhere.
- ⚠️ **The offline service-worker cache covers `Today` and the app shell chrome
  only.** `Growth` and all six Area pages stay dark without Tailscale —
  deliberately, because the Check-in already carries the day ahead, at-risk
  streaks and the coaching note into chat.
- **The four empty/failure states must be visibly different from each other,
  everywhere they appear.**

## Testing Decisions

**What makes a good test here:** for a visual product, screenshots carry more
signal than markup assertions. Per the workspace testing rules, visual
regression is the primary instrument and unit tests cover logic, not layout.

Tested at the **frontend widget seam plus Playwright visual regression**.

- **Visual regression** at **320 / 768 / 1024 / 1440**, ⚠️ **both themes**, for:
  Today (good day and alert-zone day), Growth (each window), an Area page
  (populated and day-one empty), `/inbox` (queued and drained), the deep-linked
  create form, the LogEntry sheet, the version-history strip, and the sweep
  preview.
- ⚠️ **The four empty/failure states must be visually distinct** — assert by
  screenshot, and assert `unreachable` names Tailscale and is **not**
  `--bad`-tinted while `empty-and-broken` is.
- ⚠️ **Heatmap greyscale test** — render the six states desaturated and assert
  they remain distinguishable, proving shape-not-hue encoding.
- **Today's invariants** — order never changes across data states; no range
  control exists; nothing truncates with a large dataset; ⚠️ the alert zone is
  **absent** on a good day.
- **Growth's invariants** — ⚠️ a `since` date is present on every window
  including all-time; no lifetime total is rendered anywhere; the Level renders
  as a marker, not a bar.
- **Supersede vs correct** — ⚠️ assert the two are separate controls, that
  supersede is the default, that its confirmation states the effective date,
  and that **no code path chooses between them based on the magnitude of the
  change**.
- **Accessibility** — automated checks, keyboard navigation, reduced-motion,
  and colour contrast in both themes.
- **Offline** — with the network cut, Today and the shell render from cache;
  Growth and Area pages show the unreachable state naming Tailscale.
- **Day one** — ⚠️ with an empty database, every Area page and both cross-Area
  screens still look designed.

**Prior art:** ⚠️ the six prototypes in [prototypes/](../../prototypes/) are the
reference renderings. Diff against them rather than inventing new baselines.

## Validation gate

Phase 8 does not start until all hold:

- [ ] Visual regression passes at four breakpoints in both themes.
- [ ] The four empty/failure states are visually distinct; unreachable names
      Tailscale and is not `--bad`.
- [ ] The heatmap's six states survive greyscale.
- [ ] Today: fixed order, no range control, truncates nothing, alert zone
      absent on a good day.
- [ ] Growth: `since` on every window; no lifetime total; Level is a marker.
- [ ] Supersede and correct are separate, and nothing infers between them.
- [ ] Sweep preview shows counts **and** the XP blast radius; undo is one
      batch.
- [ ] Day-one empty state looks designed on every surface.
- [ ] Add to Home Screen works; Today renders offline.

## Out of Scope

- **Any Telegram message** — phase 8 and 9. ⚠️ Note LVTM-0028 **does not
  apply** there: nothing about a chat message is HTML.
- **Generating coaching prose** — phase 9. This phase renders and versions it.
- **New widgets.** The nine from phase 6 are the kit.
- **A login screen.** There is none.
- **Making `Growth` or Area pages available offline.** Deliberately dark.
- **Bespoke Area pages.** ⚠️ There are none — proposing one reopens
  LVTM-0017.

## Further Notes

⚠️ **The prototypes hold decisions that prose does not.** Ticket 06 built all
four candidate directions as live pages rendering the *same* markup, because
section order was already fixed and only voice, marks, type and encoding were
ever on the table. The winner is in [prototypes/](../../prototypes/) along with
the losers, kept as the evidence. **It is throwaway and is not the component
kit — do not extend it**; build the real kit against it.

The framing worth carrying: `Today` and `Growth` are not two time horizons.
They are two verbs. Any feature that feels like it belongs on both is probably
a fact that should ride a **Receipt** instead.
