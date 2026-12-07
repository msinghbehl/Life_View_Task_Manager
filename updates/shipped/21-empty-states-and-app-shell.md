# 21 — Empty states & the app shell

Status: shipped
Type: wayfinder:prototype
Assignee: msinghbehl

Blocked by: [17-forms-sheets-and-corrections](../shipped/17-forms-sheets-and-corrections.md) ✅, [18-curation-surfaces](../shipped/18-curation-surfaces.md) ✅, [19-growth-view-in-full](../shipped/19-growth-view-in-full.md) ✅

## Question

The cross-cutting pass, deliberately last: it needs every other surface to
exist before its states can be drawn. Inherits
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).

### The four empty/failure states (05 D8)

They must be **visibly different from each other**, everywhere they appear:

- **empty-and-correct** — nothing here, and that is fine
- **empty-and-complete** — ⚠️ **a win**, not an absence
- **empty-and-broken** — with a **Fix** action
- **unreachable** — ⚠️ must **name Tailscale**, with Retry. Behind
  [LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md) this is
  routine rather than a crash, and it is the failure that points at its own
  one-toggle fix.

06 drew two of these in passing (the drained inbox, day-one Leisure). The
broken and unreachable pair were not drawn at all.

### ⚠️ Day one is the first thing anyone sees

[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md) imports
nothing, so **every Area is empty on day one** — 11 D10's empty page (05 D8's
`empty` reason plus one create affordance, and **no** `0%` share) is not an
edge case. Check it against 05 D5's *populated but mostly omitted* page too:
does a page rendering two of seven sections still look designed?

### The app shell

It runs under real HTTPS via `tailscale serve`, so **Add to Home Screen** is
available and the app can launch chrome-free. A **manifest and icon set are in
scope** (03). There is no login screen to design — zero public ports means no
authentication anywhere in this repo.

### Then size the offline cache

This is the ticket that discharges the map's long-standing *offline viewing*
fog. With every surface drawn, the question becomes answerable: **how much of
a view is worth a read-only service-worker cache?**

Size it against **browsing** only — 07 already pushes the day ahead, at-risk
streaks, Pace warnings and the coaching note into a chat that survives
Tailscale being off, and 04 D7 keeps `/remaining` alive. What stays dark is
`Growth` plus the Area pages: history, charts, the heatmap.

## Resolution — 2026-08-30

Five surfaces built as one live, click-through prototype at
[`prototypes/21-empty-states-and-app-shell.html`](../../prototypes/21-empty-states-and-app-shell.html),
inheriting [LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md).
Only the four empty/failure states carried a genuine, ticket-named tension —
two of the four were never drawn at all, and the palette they'd have to
share is deliberately thin — so that surface got a three-way contest. Day
one vs. partial, the app shell, and the offline cache scope each had a shape
the map had already mostly settled (11 D10, 03, 07/04 D7), so each got one
confident design, checked at states instead. This is the map's last ticket:
closing it reaches the destination.

### D1 — The four states: `--bad` widens from "a breach" to "a breach or a real failure," never to "routine"

Three encodings were built: neutral outline glyphs with no colour anywhere
except the good glyph on empty-and-complete; empty-and-broken borrowing a
real `--bad`-tinted zone while unreachable stays neutral; and both failure
states sharing one muted, colour-free zone told apart only by glyph and
copy. **The second — broken borrows `--bad`, unreachable stays neutral —
won.** [LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
reserves `--bad` for "a breach and the alert zone," and empty-and-broken is
neither in the domain sense — but the user's call is that a genuine fetch
failure is real enough to earn the alarm treatment regardless, while
unreachable must stay calmer than that, since the ticket itself calls it
routine rather than a crash: naming Tailscale and offering Retry is a
different kind of state than an app bug, and colour is what keeps that
difference legible at a glance. Filed as an addendum on
[LVTM-0028](../../docs/adr/0028-the-visual-language-is-sodium-instrument-light-first.md)
rather than a new ADR — the reservation widens, it doesn't change shape.

### D2 — The same encoding, checked across four real hosts

No contest — D1's winner applied directly to Financial's empty Habits
section (empty-and-correct), the drained Inbox (empty-and-complete, reusing
[18](../shipped/18-curation-surfaces.md) D1's `--good` treatment verbatim),
Fitness's Habits section failing to fetch (empty-and-broken, with Fix), and
`Today` with Tailscale off (unreachable, naming Tailscale, with Retry). The
encoding read correctly in every host without a bespoke variant per widget —
confirming the four states are one small shared component, not four
one-off treatments.

### D3 — Day one vs. partial: the empty sections stay quiet, so a sparse page reads as sparse, not broken

One confident build, checked at two states. Day one draws
[11](../shipped/11-area-views-spec.md) D10's already-settled shape directly
— [05](../shipped/05-view-grammar-and-widget-kit.md) D8's empty-and-correct
reason plus exactly one create affordance per section, no `0%` share since a
share of zero XP has no denominator. The harder case the ticket named —
two of seven sections populated — reuses the identical quiet,
undecorated empty-and-correct treatment for the five empty sections, which
is what keeps the page reading as genuinely sparse rather than half-broken:
nothing on the page competes with empty-and-broken's alarm treatment from
D1, so a page with real gaps never looks like a page with a bug.

### D4 — The app shell: no contest, because there was nothing to contest

[LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md) already
settled that zero public ports means no login screen anywhere in this repo
— there is nothing to log into, so a login screen would be dead code with
no security purpose. The only real design work was the icon (a near-black
tile carrying a single sodium-amber instrument-needle mark, rather than a
generic gauge or checkmark glyph) and confirming the manifest actually
produces a chrome-free, standalone launch straight into `Today` under the
OS status bar, with no browser address bar.

### D5 — The offline cache: `Today` and the shell chrome only, everything else stays dark

Confirmed as the ticket's own reasoning pointed: a read-only
service-worker cache covers `Today` and the app shell chrome (nav, tab
bar); `Growth` and all six Area pages stay dark without Tailscale. This
discharges the map's oldest open fog patch. [07](../shipped/07-notifications-motivational-nudges.md)'s
Check-in already carries the day ahead, at-risk streaks, Pace warnings and
the monthly coaching note into a chat that survives Tailscale being off,
and [04](../shipped/04-telegram-bot-evolution.md) D7 keeps `/remaining`
alive there too — so `Today`'s live gauges were the one real browsing gap
left to close. `Growth` and the Area pages are named **review layers**
([11](../shipped/11-area-views-spec.md) D1, [12](../shipped/12-dashboard-and-heatmap.md)) —
history, charts, the heatmap — and reaching them needs a real connection
regardless of what's cached. Drawn live in the prototype's second state:
`Today` renders from cache while `Growth`, tapped with Tailscale off,
renders D1's unreachable treatment rather than a blank screen or a generic
network error — the two decisions are the same mechanism, not two
unrelated ones.

⚠️ The prototype is throwaway and still holds every rejected variant, kept
as the evidence for D1. It is not the component kit — do not extend it.

**The map has no open tickets after this one.** [21](../shipped/21-empty-states-and-app-shell.md)
was the map's last blocker of the cutover date (08 D3) — a fully built v1
now stands behind the switch, and the destination named at the top of the
map (a complete, build-ready spec, ready to hand off to implementation) is
reached.
