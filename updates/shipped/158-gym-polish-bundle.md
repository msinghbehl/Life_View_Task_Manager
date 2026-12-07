# 158 — Gym polish: a Gain on the receipt, days since each muscle, two small bugs

Status: accepted 2026-11-30 (f1854a4; verify-all PASS 44 at f1854a4, .verify-runs/verify-all-2026-11-30T20-30-44Z.txt)
Raised by: the orchestrator's backlog triage, 2026-11-14, agreed by the user

One pass, five small pieces:

1. **A Gain rides the finish receipt** (was [134](../shipped/134-a-new-best-rides-the-finish-receipt.md),
   folded in 2026-11-28). When finishing a Session records a **Gain**
   (LVTM-0039: beats the exercise's 3-week best set, 3+ reps, higher
   `epley_strength`), `SessionFinished` says so: caused by a write, so it
   rides that write's receipt (LVTM-0015) and needs no push. ⚠️ Use 147a's
   `core.training.gain.session_gains`, not 134's original "new best e1RM"
   (`exercise_pr_e1rm`, all-time): two definitions of "you got stronger"
   would let the receipt and the Stall rule disagree about the same set.
2. **Days since each muscle was trained** (was
   [136](../shipped/136-days-since-each-muscle-was-trained.md), folded in
   2026-11-28): beside coverage's weekly sets per muscle, how many days ago
   each muscle last got a logged set. A plain fold over the set log.
3. **Search: "chin ups" misses Chin-Up first** (154's known weak spot). A
   2-character name word (`up`) only matches a query word exactly, so `ups`
   never matches it.
4. **Controls under the tab bar on a small phone, and an inert scroller.**
   148 found `.page__scroll` is an inert overflow ancestor, so `position:
   sticky` inside it never sticks; `/train` opted out with
   `page__scroll--flow`. On iPhone SE, `dusk-shell-growth` had to centre the
   Growth chart-view radio because a plain scroll left it under the tab bar
   (156).
5. **The measured Goal block's `.goal-ends` line overflows the panel at
   iPhone SE width** (found by 147b's `goal-plan` journey, step 4; older
   than 147b).

134 and 136 are folded in above and closed as merged into 158.

# Implementation spec

## What the code says today (read 2026-11-30)

- `POST /sessions/{id}/finish` (`api_routes/training_sessions.py`) answers
  `{"ok": true}` and nothing else. `TrainPage` snapshots `{logged, total,
  sessionId}` at the moment Finish succeeds and renders `SessionFinished`
  from that snapshot, never from a refetch (107d's reason, still load-bearing).
  The bot never finishes a Session, so the web receipt is the only receipt.
- `core.training.gain.session_gains(conn, session_id, exercise_id)` returns
  the Session's live sets of that exercise that are Gains, in set order. The
  Stall rule (`progression.py:223`) already reads it.
- Coverage: `core.training.coverage_logged.logged_coverage` folds finished,
  live Sessions' live sets of one Program over a 7d/30d window, joined
  through `exercise_muscle` (role primary/secondary). `GET /coverage` returns
  one item per muscle; `CoveragePanel.tsx` renders it.
- Search: `core/training/exercise_search.py` `_matches` allows a prefix only
  when both words are ≥3 characters, so `ups` vs `up` is neither equal nor a
  prefix match.
- Sticky: the only `position: sticky` inside a page scroller is
  `.training-bar` on `/train`, which works because of `page__scroll--flow`.
  `.training-numpad__footer` sticks inside its own sheet (a real scroller)
  and the Mac sidebar's sticky tab bar is outside `.page__scroll`; both are
  fine. `.page__scroll` is `overflow-y: auto` on every page but never
  overflows: the document scrolls. `.app-shell` pads its bottom by
  `96px + safe-area` for the floating tab bar, but nothing tells the
  browser's own scrolling (focus, `scrollIntoView`, anchor jumps) about it.
- `.goal-ends` (`area.css`) is a flex row of three `white-space: nowrap`
  spans (start, done-of, target) with `justify-content: space-between`; at
  iPhone SE's 320px content width, with long unit labels, it overflows.

## Decisions

- **D1. The finish response carries the Gains; the receipt shows them.**
  `POST /sessions/{id}/finish` answers `{"ok": true, "gains": [...]}`, one
  item per exercise in the Session with at least one Gain, in the order the
  exercises first appear in the Session: `{"exercise_id", "name", "load",
  "reps", "timed"}` for that exercise's **strongest** Gain set (by gain.py's
  own `_strength`, ties to the later set: reuse it, do not write a second
  ordering). Computed **after** `finish_session` commits, by
  `session_gains`, inside one new core function
  (`core.training.gain.finished_gains(conn, session_id)`) so the route owns
  no rule. No Gain → `"gains": []`.
  - `TrainPage`'s snapshot gains a `gains` field taken from the finish
    response itself (not a refetch). `SessionFinished` renders, under
    "N of M sets recorded.", one line per Gain, e.g. **"Gain: Bench Press
    80 kg × 6"**, in the mono figure face (LVTM-0036: every figure is
    JetBrains Mono). Bodyweight reads "× 12" with no load; timed reads
    "45 s". Use the existing load/amount formatters; no new unit code.
  - Colour: a Gain is *your own activity*, so the amber signal, **never
    `--good`** (that is for empty-and-complete wins) and never `--bad`. No
    animation, confetti or push.
  - ⚠️ **No `exercise_pr_e1rm`, no "all-time best", nowhere in this
    receipt.** One definition of "you got stronger" (LVTM-0039).
  - `tests/test_web_api_contract.py` must still pass; update
    `web/src/lib/trainingApi.ts`'s finish type, never cast.
- **D2. Days since, per muscle, on the coverage response.** Each
  `GET /coverage` item gains `"days_since": int | null`: `today −
  max(occurred_on)` over the **same** set the coverage fold reads (this
  Program, finished, live Session, live set) where the exercise has that
  muscle as **primary**. Not windowed: a muscle last trained 45 days ago
  reads 45 under `window=7d` too (the window bounds volume, not recency,
  LVTM-0018). Never trained → `null`. A fold on every read (LVTM-0006);
  nothing stored. New function `core.training.coverage_logged.days_since`
  (or a sibling module if `coverage_logged.py` would pass 300 lines; it is
  at 250).
  - Why primary only: a secondary role counts half a *set* by declared
    convention (ADR 0035); counting it as a full "trained" day would let
    every pressing day reset triceps to 0. Volume stays as it is.
  - `CoveragePanel` shows it beside the weekly sets as a mono figure,
    "3d ago" / "today" / "never". Not coloured by age: no threshold is
    tuned here (LVTM-0021's spirit; urgency is not volume).
- **D3. Search: a plural query word matches its singular.** In
  `exercise_search.py`, before the equality test, a query word ending in
  `s` (not `ss`, length ≥3) also counts as equal to a name word equal to it
  without the `s`. Query side only, matching how abbreviations expand on the
  query side only. `"chin ups"` → `Chin-Up` first. Every existing case in
  `tests/test_exercise_search.py` passes unchanged, including `"up"` →
  `Chin-Up` only and `"presses"` → `Incline Press`.
- **D4. The page scroller stops pretending; the browser knows the tab
  bar.**
  - **D4a.** `.page__scroll` is no longer an overflow container anywhere
    (`overflow: visible`, the default); delete the `page__scroll--flow`
    modifier, its CSS in `training.css`, and its two uses
    (`TrainPage.tsx`, `CardEditorPage.tsx`). `.training-bar` must still
    stick. Prove first, in the real app on a phone and at Mac width, that
    the document (not `.page__scroll`) is what scrolls on every route; if
    any route's `.page__scroll` really does overflow, stop and report it
    rather than change that route.
  - **D4b.** `html { scroll-padding-bottom: calc(96px +
    env(safe-area-inset-bottom, 0px)) }` under 900px (one token shared with
    `.app-shell`'s padding, not a second literal), and `scroll-padding-top`
    for any sticky header that exists on that route (`.training-bar`'s
    height on `/train`). At ≥900px the tab bar is a sidebar: no bottom
    padding.
  - Then `dusk-shell-growth.mjs` drops its `scrollIntoView({ block:
    'center' })` workaround for a plain `scrollIntoView()` (or Playwright's
    own scroll) and still passes on iPhone SE: that is the acceptance test
    for D4b.
- **D5. `.goal-ends` wraps instead of overflowing.** `flex-wrap: wrap` with
  a row gap, keeping each span `nowrap` so a figure is never split
  mid-number; the target span keeps right alignment when it wraps
  (`margin-left: auto`). No smaller font: figures stay readable.
  `goal-plan.mjs` step 4 at iPhone SE measures no horizontal overflow of
  `.goal-ends` beyond its panel.

## Out of scope

- Any push for a Gain (LVTM-0015: it rides the receipt).
- A per-muscle "overdue" colour or alert (no tuned thresholds).
- A Gain on the finished-Session review page (`/train/sessions/{id}`):
  that is a review surface; the receipt is the moment.
- The search ranking order beyond D3.

## Acceptance

Each item is proved by a test that fails with the change reverted (CLAUDE.md:
a test that cannot fail is not coverage). Name the mutant for each in the
report.

1. pytest: finishing a Session with a Gain returns it (strongest set,
   right shape); without a Gain returns `[]`; a voided Gain set is not
   returned; the Stall rule and the receipt agree on one fixture (same
   `session_gains`). Mutant: swap in `exercise_pr_e1rm`, or drop the
   strongest-set pick.
2. Playwright (`training.spec.ts` or a new spec): the finish receipt shows
   the Gain line from the mocked finish response, and shows none for
   `gains: []`.
3. pytest: `days_since` is `null` for an untrained muscle, counts primary
   only, ignores unfinished and voided Sessions and voided sets, is not
   bounded by `window`. Mutant: count secondary, or apply the window.
4. Playwright: `CoveragePanel` renders "today", "Nd ago" and "never".
5. pytest: `"chin ups"` → `Chin-Up` first; all of 154's cases unchanged.
   Mutant: remove the plural rule.
6. verify-lifeview, both devices and themes: `/train` bar still sticks
   (148's journey), `dusk-shell-growth` passes **without** the centring
   workaround on iPhone SE, `goal-plan` step 4 has no `.goal-ends`
   overflow.
7. A green full `scripts/verify-all`, cited by its summary file.
   `tests/test_file_size_budget.py` passes; lower any pin a change shrinks.

## Notes for the agent

- Never open `lifeview.db` or `~/LifeView/data/lifeview.db`; journeys use
  isolated instances. Never build into `web/dist`. Never start `bot.py`.
  Never use ports 8000/5173/4173 for your own servers.
- No private names (real Goal/Habit/Allowance/food names) in code, tests,
  commits or reports. Use invented exercise names in fixtures if a real
  catalogue name is not needed.
- Commit per decision; stage files by explicit path.

## Outcome (2026-11-30)

Commits cf05c22 (D1), 423bf72 (D2), 80aeb54 (D3), f2239e4 (D5), e8d7a78
(D4), f1854a4 (re-recorded snapshots). D4a's stop condition did not
trigger: on every route `.page__scroll` never overflowed. Loads on the
receipt read in lb, like every other training screen. The orchestrator's
own mutants: dropping `finished_at` from `days_since` is caught; letting
`ss` count as a plural survives, because any word it would admit is already
a 3+ character prefix match, so that guard is unobservable, not uncovered.
