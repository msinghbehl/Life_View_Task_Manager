# 80 — Bug: a cached `Today` looked exactly like a live one

Status: **shipped**
Reported by: the user, 2026-09-15, from real use

> *"For some reason the Tailscale link on my iPhone for the webUI doesn't
> show the updated view but a previous one, while the webUI view on my Mac
> is current. I have completed all tasks for today but my iPhone view
> shows some still pending."*

## Ruled out first

- **The build is not stale.** No file under `web/src` is newer than
  `web/dist`, so both devices are served identical code.
- **React Query is not holding it.** `staleTime` is 10s with
  refetch-on-focus — a resumed app refetches.
- **The tailnet is not slow from the Mac.** 25–42 ms, three runs.

## Three real findings, all in the caching layer

**1. `sw.ts` gave the network 3 seconds, then silently served the cache.**
`NetworkFirst({ networkTimeoutSeconds: 3 })`. A phone waking from sleep
re-establishes Tailscale, wakes its radio and may relay via DERP; three
seconds is routinely not enough. The Mac, on a warm direct connection,
never hit that timeout — **which is exactly why this looked like an
iPhone-only fault.**

**2. That cache had no expiry at all.** No `ExpirationPlugin`, so an entry
never aged out and the fallback could be arbitrarily old. A day-old gauge
is worse than no gauge: it is a confident, wrong number.

**3. The API never said its responses were uncacheable.** No
`Cache-Control`, no `ETag`, no `Vary` — verified against the running
server. Every response here is a fold read live from the database
(LVTM-0006), stale the moment anything is logged, and nothing downstream
was told.

## ⚠️ But the actual bug is that none of it was visible

`Today` renders **no `OfflineGate`** — that covers `Growth` and Area
pages, which stay dark without Tailscale, while `Today`'s whole point is
surviving offline (ticket 28). The consequence nobody had drawn out: **a
cached `Today` is pixel-identical to a live one.** The phone showing
two-day-old gauges and completed tasks still sitting as pending looked
exactly as authoritative as the Mac beside it showing the truth.

That is this project's recurring enemy in a new place — the same shape as
ticket 76's unattributable Forgone figure and `{"ok": true}` on a write
that never happened. A wrong number that looks right.

## The fix

| | |
|---|---|
| `Cache-Control: no-store` on every JSON response | keyed on **content type**, never a path prefix — this API has no `/api` namespace, so a prefix list would be the same hand-maintained trap that produced ticket 77 |
| `networkTimeoutSeconds` 3 → 10 | a realistic budget for a phone re-establishing Tailscale |
| `ExpirationPlugin`, 24h / 32 entries | the fallback can no longer be ancient |
| `x-lv-from-cache` stamped by the worker | the worker is the only layer that knows which it served, so it has to say |
| `StaleDataBanner` on `Today` | *"Showing saved data from 2 hr ago — can't reach the VPS. Check Tailscale."* + Retry |

⚠️ **A banner, not a gate.** Gating `Today` would throw away the offline
copy, which is the feature. Showing it **and labelling it** keeps both.

⚠️ **Not `--bad`, and `role="status"` not `alert`.** Losing Tailscale is
routine (LVTM-0005: the app is reachable only over it), and LVTM-0028
reserves `--bad` for breaches and the alert zone. It names Tailscale for
the same reason `unreachable` does: that is the one-toggle fix.

⚠️ **Above the alert zone, not inside it.** LVTM-0021 admits only *"a
persistent, decaying condition that nothing will re-announce"*, and this
is neither — it vanishes the moment the network answers.

⚠️ The middleware is registered **before** `_spa_for_html_navigation`,
making it the inner one. A JSON path rewritten to the shell (ticket 77)
comes back as a cacheable shell, not an API read, and must not inherit
`no-store`. Pinned by its own test.

## ⚠️ Two mistakes of mine, caught by testing

**A single "was the last response cached?" flag was meaningless.**
`Today` issues ~6 reads in parallel; one cached gauge followed by five
live reads cleared the flag instantly, so the banner never appeared for
the exact situation it exists for. Now tracked **per URL** — a read stays
stale until a *live* response for that same URL replaces it, and the
banner reports the **oldest** stale copy, which is the worst the user is
looking at rather than the most flattering.

**Subscribing in `useEffect` missed the first response.** The initial API
read frequently lands before an effect can subscribe, so the banner
silently never mounted. `useSyncExternalStore` removes that race by
construction — with a **primitive** snapshot, since it compares by
identity and a fresh `Date` each call would loop forever.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| API advertises `max-age=3600` instead of `no-store` | 6 failures |
| `no-store` on *everything*, shell included | the shell-stays-cacheable test |
| Client watches a header the worker never sends | 2 failures |
| Every response claims to be cached | the live-page-says-nothing test |
| Revert to the single last-seen flag | 2 failures |

- 2986 Python tests pass (8 new), ruff clean, `tsc --noEmit` clean.
- 334 e2e passed, 0 failed, across Chromium/Firefox/WebKit (3 new).
- Confirmed live over the tailnet: `cache-control: no-store` on the API,
  and the rebuilt `sw.js` carries the 10s timeout and the cache marker.

## Also fixed while here

`workbox-precaching`, `workbox-routing`, `workbox-strategies` and
`workbox-expiration` were all imported by `sw.ts` while being **undeclared
transitive dependencies**. A differently-hoisted `npm install` would have
broken the build with no warning. Now pinned explicitly at `^7.4.1`.

## What the user needs to do once

The phone is running the **old** service worker until it picks up the new
one. `registerType: 'autoUpdate'` with `skipWaiting` means that happens on
the next load — but if the PWA was added to the Home Screen and only ever
resumed, force it: close the app fully (swipe up from the app switcher)
and reopen, or open the link in Safari and pull-to-refresh. From then on
the banner will say when the data is stale.
