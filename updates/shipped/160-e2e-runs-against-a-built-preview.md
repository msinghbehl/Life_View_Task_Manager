# 160 — The browser tests run against a built preview, not the dev server

Status: shipped 2026-11-29 (fe9fec1; verify-all PASS 44 at fe9fec1, 11m51s)
Raised by: the user, 2026-11-27, agreeing to 159's open question ("I agree
with run browser tests against a built preview")

## Why

Every Playwright spec runs against the Vite dev server on :5173. That server
is the thing that dies mid-run inside Node's V8 (nodejs/node#66870, Node
v25.9 here; 159 D4b): it transforms modules on request, and the crash is in
that path. 159 contained the damage (`scripts/run-e2e` names the death and
reruns once); this removes the cause. 159's trial pointed chromium + mobile at
the existing `vite preview` on :4173 with service workers blocked: 630 of 631
passed in 1m47s against the dev server's ~5m. The one failure was
`offline.spec.ts`, which needs the service worker by design.

A second reason found while specifying this: `vite preview` inherits
`server.proxy`, which forwards `/health`, `/widgets`, `/views` and
`/pinning` to `127.0.0.1:8000`. Since the 2026-11-01 cutover that is the
**live app**. So today a request a spec forgot to mock quietly reads the live
API (dev server and preview alike) instead of failing.

# Implementation spec

## Decisions

- **D1. One server: the built preview.** `web/playwright.config.ts` drops the
  dev-server `webServer` entry. The existing build-and-preview entry
  (`dist-e2e/`, port 4173, `reuseExistingServer: false`) serves every spec,
  and `use.baseURL` becomes `http://localhost:4173`. Never `web/dist`, never
  `npm run build` (the config's existing ⚠️ stays). `offline.spec.ts`'s own
  `test.use({ baseURL })` becomes redundant; remove it.
- **D2. Service workers are blocked except where they are the subject.**
  `use.serviceWorkers: 'block'` globally, because a registered `sw.ts`
  answers fetches before `page.route` sees them, so mocks would silently
  stop applying. `offline.spec.ts` alone opts back in
  (`test.use({ serviceWorkers: 'allow' })`) and must pass unchanged in what
  it asserts.
- **D3. An unmocked request fails; it never reaches :8000.** The e2e
  preview must not proxy to the live app. Give e2e its own preview config
  (e.g. `preview.proxy: {}` behind an env flag the webServer command sets, or
  a `vite.e2e.config.ts`), without changing `npm run dev`'s proxy, which is
  for local development. Add a check that fails if the e2e preview would
  proxy anything to port 8000 (a test reading the resolved config, or a spec
  that requests an unmocked `/health` and expects it not to be the live
  answer, whichever actually bites; prove it by mutation). If any spec turns
  out to depend on an unmocked request succeeding, STOP and list them: that
  spec was reading the live app.
- **D3a (amended 2026-11-27, after the implementer's D3 STOP).** The audit
  (unmocked requests answered 502 and logged, chromium `--workers=1`) found
  four specs that were reading the live app through the proxy:
  `streaks.spec.ts` "Area page links" `:191`, `:275`, `:289` (the Goal
  block's link sheet calls `GET /widgets/filtered-list?status=Open&window=all&all_areas=true`,
  which `mockFitness` in `areaFixtures.ts` never mocks; the sibling `:235`
  mocks it and passes), and `offline.spec.ts:47` (no `mockApi`: it filled the
  service-worker cache from **live** Today data and asserted only that
  `today-page` is visible). Decided: **mock them, don't relax D3.**
  `mockFitness` mocks `filtered-list` (follow `:235`'s shape; the three tests
  then assert exactly what they asserted before). `offline.spec.ts:47` mocks
  Today's routes before it warms the cache, so the cache it then reads is
  fixture data; what it asserts is unchanged. The 502 answer for unmocked
  requests stays, so a future forgotten mock fails instead of reading the
  live app.
- **D4. Visual snapshots do not get re-baselined to make this pass.** A
  production build should render the same pixels. Run the `*.visual.spec.ts`
  files unchanged. If any differ, STOP and report which and the diff images;
  do not run `--update-snapshots`.
- **D4a (amended 2026-11-27).** `versioning.visual.spec.ts` "Version-history
  strip, light, 320px" failed 1 in 32 under `--repeat-each` on the preview:
  the actual image has the strip **not yet open**, so it is a timing race the
  faster server exposes, not a rendering difference. Fix the wait (screenshot
  only once the strip is open and settled, as 159 D4 did for Growth), never
  the snapshot, and show 40 in a row passing.
- **D5. All four projects, both modes.** `chromium`, `mobile`, `firefox`,
  `webkit` all run against the preview, so `scripts/run-e2e` (full) and
  `--quick` (chromium + mobile) both work. 159's trial never tried firefox or
  webkit; a failure there that the dev server did not have is a finding to
  report with its cause, not a reason to exclude the project.
- **D6. The watchdog follows the server.** `scripts/run-e2e`'s default
  `E2E_PROBE_URLS` and its `REFUSED` pattern name :4173 only once :5173 is
  gone; its tests in `tests/test_run_e2e.py` follow. Keep the watchdog: a
  preview can still die, it just should not.
- **D7. Nothing else changes:** which specs run, retries (`0` locally), the
  `dist-e2e/` directory, `train-sheet-geometry` and the journeys (they use
  `lv-verify`'s own instance, not Playwright's servers).

## Tests

- D3's no-live-proxy check, proven by mutation (restore the inherited proxy
  and watch it fail).
- D2: a spec, or the config test, proving mocks still apply with service
  workers blocked; `offline.spec.ts` passes with them allowed.
- `tests/test_run_e2e.py` updated for D6; its mutation proofs from 159 still
  bite.
- **Mutation proofs:** the proxy to 8000 restored; `serviceWorkers: 'block'`
  removed (which specs fail, and that they fail rather than pass on stale
  service-worker data); `offline.spec.ts`'s opt-in removed.
- Wall-clock of `scripts/verify-all --quick` and full `scripts/verify-all`
  on the final commit, against 159's 11m26s and 17m38s, citing each summary
  file.

## Out of scope

- Changing what any spec asserts, or dropping any spec or project.
- The journeys, `lv-verify`, CI.

- **D3b (implementer's finding).** One request class stays unmockable: in
  Firefox, `offline.spec.ts`'s service-worker test sees its worker's own
  network-first fetches reach the preview (Firefox's `setOffline` does not
  cut them, and `page.route` never sees a worker's requests). They get the
  502, never the live app, and the test passes. Firefox also sends every
  navigation past the worker while any Playwright route is registered, so
  that test unroutes before its offline reload and re-registers the mocks
  before reconnecting.
