# 130 — A rest timer between sets

Status: shipped 2026-11-07 on branch `gym-opengym-ideas`
Batch: gym ideas from openGym (128–136)

After you log a set, `/train` starts a rest countdown and keeps the phone
screen awake while a Session is open (Screen Wake Lock API, where the
browser supports it). Borrowed from openGym's `rest-alert.js`.

Constraints:

- Page-only state. Nothing stored server-side, no API route, no
  migration (browser storage holds per-viewer conveniences only; D3/D4).
- **No Telegram push.** LVTM-0015 allows three push kinds, and a rest
  alert is none of them. Any alert is in the page (vibrate/flash where
  supported).
- One rest length per Session to start (a constant, overridable on the
  page). Per-exercise rest is out of scope until asked for.
- Respects `prefers-reduced-motion`; figures in JetBrains Mono (LVTM-0036).

# Implementation spec

Web only. No API route, no migration, no Python change.

## Decisions

- **D1. The timer starts on a confirmed log.** `ExerciseBlock` gains an
  `onSetLogged?: () => void` prop, called from `logSet.mutate`'s
  existing `onSuccess` (`ExerciseBlock.tsx` ~line 259, alongside
  `setLoggingSetNo(null)`). `OpenSession` passes one handler to every
  block. A failed log never starts it.
- **D2. Remaining time is derived from a start instant, never counted
  down by decrementing state.** `remaining = restSeconds −
  floor((now − startedAt) / 1000)`, re-read on a 1 s interval and
  immediately on `visibilitychange`. A phone that locked mid-rest shows
  the right number the moment it wakes.
- **D3. The start instant survives a reload.** Store `{startedAt,
  restSeconds}` in `sessionStorage` under `lv.rest.<sessionId>`, every
  read and write in `try/catch`. Empty or throwing storage means no
  timer, never an error. iOS Safari reloads backgrounded tabs.
- **D4. Rest length.** Default 90 s. The footer timer has a `+30 s`
  button, and tapping the figure skips the rest. Remember the last
  chosen length in `localStorage` under `lv.rest.seconds` (try/catch,
  falls back to 90). Chosen means: the length at the moment a rest is
  skipped or runs out.
- **D5. Where it renders.** In the sticky `.training-footer`, between
  the `N of M sets` count and Finish, only while a rest is running or
  just finished. Running: `Rest 1:23` in `--font-num` with tabular
  numerals, `--ink`. Done: `Rest done`, `--accent` (it marks your own
  activity, LVTM-0036), stays until the next log or a tap dismisses it.
  `role="timer"` with `aria-live="off"` on the figure; a separate
  `role="status"` element announces `Rest done` once.
- **D6. When it runs out:** `navigator.vibrate?.(200)` once, inside
  `try/catch`. No sound, no Telegram push (LVTM-0015). No animation
  under `prefers-reduced-motion` (`useReducedMotion` already exists).
- **D7. Wake lock while a Session is open.** New hook
  `web/src/hooks/useWakeLock.ts`: `navigator.wakeLock.request('screen')`
  on mount when supported, re-acquired on `visibilitychange` to
  visible, released on unmount. Unsupported or rejected is silent: the
  page must work without it.
- **D8. Files.** `web/src/hooks/useRestTimer.ts` (state, storage,
  interval), `web/src/hooks/useWakeLock.ts`,
  `web/src/components/training/RestTimer.tsx` (presentational),
  edits to `OpenSession.tsx`, `ExerciseBlock.tsx`, `training.css`. Every
  file under 300 lines. Colours only from `tokens.css` variables; both
  themes must read.

## Tests (Playwright, `web/tests/e2e/training.spec.ts`, its MSW fixtures)

Use `page.clock.install()` and `page.clock.runFor(...)`, never real
waits.

1. Before any set is logged, no timer in the footer.
2. Log a set → `Rest 1:30` appears; after `runFor(30_000)` it reads
   `Rest 1:00`.
3. After `runFor(90_000)` it reads `Rest done`, and the status region
   announces it.
4. `+30 s` while running adds 30 s.
5. Tapping the figure skips: the timer disappears.
6. A failed set log (the existing failure fixture) starts no timer.
7. Reload mid-rest → the timer is still there with the correct
   remaining time.
8. Run `npm run build` and `npm run lint` in `web/`; run
   `scripts/check.sh` from the repo root (it also runs the Python
   contract tests).

**Mutation proof:** (a) start the timer before `onSuccess` (on click) →
test 6 fails; (b) decrement state instead of deriving from `startedAt`
→ test 7 fails.

## Out of scope

- Per-exercise rest lengths; sounds; any server-side state.
- Visual snapshots: if an existing visual spec logs a set, update its
  snapshot deliberately and say so.

## Comments

**Shipped 2026-11-07.** `useRestTimer` (remaining = length − elapsed since
a stored start instant), `useWakeLock`, `RestTimer` in the sticky footer.
7 e2e tests in `training.spec.ts`; the spec passes 41/41 (+1 pre-existing
webkit skip) three runs in a row on chromium, firefox and webkit; the full
e2e suite passed 827 before the test-only rewrite; `tsc -b` and `oxlint`
clean.

Tests use `page.clock.setFixedTime`, not `install()` + `runFor()`: a
paused clock stalls TanStack Query's mutation callbacks, and an unpaused
one drifts, which had forced a regex on the reload test. A frozen
`Date.now()` with real timers gives exact figures.

Mutation proof, re-run by the orchestrator:
- start on click instead of `onSuccess` → only "a failed set log starts
  no rest timer" fails;
- remaining counted from mount time → the reload test fails on all three
  browsers (implementer; expected `Rest 1:00`, received `Rest 1:30`).

Deviations: `training.css` was already over 300 lines, so the styles
live in `rest-timer.css`. `npm run build` was not run (it writes
`web/dist`); `tsc -b` covers it.

Not verified: wake lock and vibrate on a real iPhone. iOS Safari has no
Vibration API, so there you only see "Rest done".
