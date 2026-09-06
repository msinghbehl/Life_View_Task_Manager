# PLAN

## Where things stand (2026-09-06)

**Latest:** tickets [32](./updates/shipped/32-edit-any-field.md) (edit any
field) and [33](./updates/shipped/33-confirm-every-voice-write.md) (confirm
every voice write) shipped in `e4b378f`, specced and built from the two
backlog items raised while the base system was being populated. Both were
run implement → adversarially validate → fix → re-validate until their
gates were met, and **every fix was accepted only once reintroducing the
bug made a test fail**. That standard earned its keep: the first round of
33 passed 2713 tests while its central wiring was broken, and one "proof"
that Area re-filing moves historical XP turned out to assert an identity it
had supplied itself, on a fixture with no XP to move.

Two defects found by review rather than by use, both now closed: a second
write path (`edit_goal`) that silently invalidated the documented invariant
behind `progress`'s denominator — one PATCH would have 500'd the Growth
view, Area page and Goal block permanently — and a kind-keyed refusal
blacklist that let foreign fields through as `200 {"ok": true}` while
writing nothing.

Still open from those two: **32's Phase B, the web UI for editing.** The
routes and their refusals are now known-good, which was the precondition
for building the form; `PATCH` is currently reachable only by hand.

## Where things stood (2026-09-05)

All twenty-one wayfinder tickets closed the spec; all ten phase specs below
then shipped it (`updates/shipped/22`–`31`). The app is running — a Mac
standing in for the VPS ([docs/provisioning-guide-mac.md](./docs/provisioning-guide-mac.md)),
reachable only over Tailscale, bot and API under `launchd`.

Once it was actually running, a from-scratch audit re-checked every shipped
phase against its own spec, followed by an adversarial review of every fix
the audit produced. See `CLAUDE.md`'s "Post-launch stabilization" section
for the full list of what that found and closed — the short version: a
versioning bug that let re-dating a Task erase its own past, a shared
tie-break bug behind every version table, a negative-Entry-amount hole that
could manufacture budget, an orphaned-entity leak on a rejected Promote, a
frozen-keyboard focus trap, nine web-UI surfaces calling routes that were
never built (now all built, Sweep included), and voice capture — specified
back in ticket 04, never actually ported until now.

## Next

Nothing here is blocking; each is either a deliberate open decision or a
small, scoped follow-up.

- ✅ **Done 2026-09-05: the bot can create commitments**
  ([LVTM-0029](./docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md),
  amending LVTM-0009). *"Add a 3x-a-week gym habit under fitness"* now
  proposes it with every permanent field spelled out, and creates it on a
  ✅ tap. This also removed the reason to fix the old promote deep-link,
  which pointed at a form via a bare relative path the bot could not
  build a real URL for.

- **Wire the Inbox's Retry button to Telegram.** `POST /unclassified/{id}/retry`
  501s today because re-classification needs an OpenRouter call, and only
  `bot.py` makes those ([LVTM-0009](./docs/adr/0009-bot-records-events-web-configures.md)).
  The fix is a bridge-back-to-Telegram affordance, mirroring what ticket 18
  already does for an un-previewable Motivation clip — not a second
  classifier call site in the API process.
- **Build 32's Phase B: the web UI for editing.** Deliberately deferred
  until the contract was settled — a half-built form over an unsettled set
  of refusals is the worse order. Each refusal already returns the reason
  *and* the real verb, so the form's job is largely to render those rather
  than to re-derive which fields are editable.
- **Give Motivation curation a real `tags` column.** `GET /motivation`
  returns `tags: []` honestly today; there's no schema to back a real value
  yet. ⚠️ The other half of this item is now done — ticket 32 added
  `core.motivation.edit_motivation`, so the text/caption `PATCH` no longer
  writes inline SQL from the route.
- **Decide the notifier's partial-send tradeoff.** Check-in dedupe currently
  records a candidate as sent *before* its Telegram bubble confirms, so a
  failed send can lose a once-ever question (e.g. a Backfill prompt)
  rather than risk sending it twice. Both failure modes have a real cost;
  picking one is a product call, not an engineering one.
- **Reassess Sweep's candidate matching once it's actually been used.**
  Label-substring matching is deliberately loose (see `core/sweep.py`'s own
  docstring) — per-item opt-in selection is what makes that safe today, but
  if it proves too noisy in practice a sharper matcher is worth revisiting.
- **Split the five files still over the 300-line convention** — `bot.py`,
  `core/items.py`, `core/allowance_log.py`, `core/habit_log.py`,
  `core/sweep.py` — next time any of them is touched for an unrelated
  reason, rather than as a standalone refactor. (Tickets 32/33 followed
  exactly that rule for the files they *did* touch: `bot_ops/execute.py`
  314→211, `core/goals.py` 327→246, `api_routes/versions.py` 372→276,
  splitting into modules that follow the existing `*_edit.py` /
  `execute_*.py` idioms rather than inventing a new one.)

## Build order (historical — all ten phases shipped)

Each phase was sized for one worker-agent session, wired in a linear chain
with a validation gate between each; a phase didn't start until the
previous phase's gate passed. Kept here as a map of what shipped where.

| # | Phase | Spec |
|---|---|---|
| 1 | Foundation — schema, units, periods, Areas, backups | [22](./updates/shipped/22-spec-foundation-schema-units-periods.md) |
| 2 | Capture — Items, Promote, the drain queues | [23](./updates/shipped/23-spec-capture-items-promote-unsorted.md) |
| 3 | ⚠️ Commitments & the period fold — *the correctness heart* | [24](./updates/shipped/24-spec-commitments-and-the-period-fold.md) |
| 4 | Goals, Readings & the progress ladder | [25](./updates/shipped/25-spec-goals-and-measured-readings.md) |
| 5 | The economy — XP as a fold, and the Mark | [26](./updates/shipped/26-spec-the-economy-xp-as-a-fold.md) |
| 6 | The HTTP API & the view grammar | [27](./updates/shipped/27-spec-http-api-and-view-grammar.md) |
| 7 | The web UI — shell, Today, Growth, Areas, forms | [28](./updates/shipped/28-spec-web-ui-shell-today-growth-areas.md) |
| 8 | The Telegram bot — classifier, operations, receipts | [29](./updates/shipped/29-spec-telegram-bot-classifier-and-operations.md) |
| 9 | The notifier — three pushes, Stake, Motivation | [30](./updates/shipped/30-spec-notifier-pushes-stake-motivation.md) |
| 10 | Cutover — setup, the 14-day dogfood, the flip | [31](./updates/shipped/31-spec-cutover-dogfood-and-flip.md) |

Phases 1–10 expanded ticket 08's single `T− BUILD FULL v1` box; everything
from `T−1` onward was already decided and carried into phase 10 — see
[docs/provisioning-guide-mac.md](./docs/provisioning-guide-mac.md) for the
Mac-as-VPS version of that runbook actually used.

**Test seams**, fixed once and used throughout: the **HTTP API** is the primary
seam (real temp SQLite, covering core, hand-written SQL and serialization);
the **`core/` folds** are tested as pure functions, where the correctness
density is highest and the combinations are unreachable over HTTP; the **bot**
is tested at the operation-list boundary with the model mocked; the
**frontend** is tested by widget behaviour plus Playwright visual regression.
2,656 Python tests and 177 Playwright tests (chromium) currently pass.

What **is** settled — as of [03 — Backend & data
architecture](./updates/shipped/03-backend-data-architecture.md), 2026-08-18
— is the shape of the thing that got built. Recording it here so the plan
has a skeleton to hang phases on.

## Target architecture

```
iPhone / Mac ──[Tailscale / WireGuard]── VPS (~$4-5/mo, always on)
                                          │
                                          ├── api.py    FastAPI: JSON API
                                          │              + static React build
                                          ├── bot.py    Telegram long-poll
                                          │              + scheduler/notifier
                                          └── core/     one implementation
                                               │         of every rule
                                               └── lifeview.db   SQLite (WAL)

zero public ports · no auth code · no Google dependency
```

`core/` layout as it actually shipped — no `ledger.py`: LVTM-0026 removed
the Ledger entirely, and the economy folds `entries`/`habit_log` directly:

```
core/
  db.py, units.py, periods.py, versions.py    foundation: connection/
                                               migrations, the Unit enum,
                                               period boundaries, resolve_as_of
  areas.py, items.py, promote.py              Areas, capture, Promote
  habits.py, habit_log.py                     Habit config + completions/pauses
  allowances.py, allowance_log.py             Allowance config + entries/pauses
  entries.py, task_due_dates.py               the Entry log, Task due-date versions
  goals.py, goal_readings.py, goal_progress.py,
  goal_extensions.py, goal_reviews.py,
  goal_overdue.py                             Goals, Readings, the ladder, overdue fold
  economy_*.py, xp_rates.py, heatmap.py       the XP fold (one module per
                                               entity kind) and its Mark
  repair_hooks.py, coaching_regen_queue.py    shared Correction/Backfill ->
                                               xp_high_water + regen-queue hooks
  motivation.py, unclassified.py,
  coaching_note.py                            Motivation library, held
                                               captures, the coaching archive
  sweep.py, sweep_apply.py                    the bulk re-tag preview/apply/undo
  pinning.py, views.py, backup.py             pin state, saved scopes, VACUUM INTO
```

## The five rules everything else follows from

1. **Nothing derived is stored.** Streaks, shields, `Remaining`, `Pace`, XP
   totals and even period outcomes are folded from append-only logs on every
   read. `best_streak` is the sole exception.
   → [LVTM-0006](./docs/adr/0006-nothing-derived-is-stored.md)
2. **No floats in amounts.** Integer counts of the unit's smallest
   increment; the `Unit` enum owns the scale.
   → [LVTM-0007](./docs/adr/0007-amounts-are-scaled-integers.md)
3. **Nothing is hard-deleted**, and ids never repeat
   (`INTEGER PRIMARY KEY AUTOINCREMENT`).
   → [LVTM-0002](./docs/adr/0002-stable-ids-and-soft-delete.md)
4. **Period alignment follows reconciliation** — anchored weeks for
   N-per-week Habits, calendar alignment for Allowances.
   → [LVTM-0008](./docs/adr/0008-period-alignment-follows-reconciliation.md)
5. **Zero public ports**, so there is no auth code to write — coupled to
   sharing being out of scope.
   → [LVTM-0005](./docs/adr/0005-single-vps-sqlite-tailscale.md)

## Known build order constraints

- The **schema** comes first; `bot.py`, `api.py` and every `core/` module
  write against it.
- **The database starts truly empty** — six seeded Areas plus `Unsorted`,
  nothing else. ⚠️ **There is no migration script and no import**
  ([08](./updates/shipped/08-migration-phased-cutover-plan.md) D1/D2,
  [LVTM-0016](./docs/adr/0016-the-new-system-starts-empty.md)). This deletes
  a whole workstream that earlier drafts of this file assumed.
- ⚠️ **Backups run from dogfood day one**, not from the flip — 03 D10's rule
  is *before the first write*, and under 08 D4 the dogfood window's data is
  kept rather than rehearsed.
- ⚠️ **The old Digest is silenced at dogfood start, not at the flip** — the
  new Check-in cannot be evaluated while a competing digest fires, and that
  evaluation is the entire purpose of the window.
- **Two bots on two tokens** — Telegram allows one long-poll consumer per
  token, so the old bot needs its own to stay alive.
- Task_IQ is **supervised and kept indefinitely** as a hot standby (08 D6/D7)
  — permanent, not "until each phase is trusted".

## Ongoing costs

| Item | Cost |
|---|---|
| VPS | ~$4–5/month |
| OpenRouter (classification) | ~$0.25–1/month (04 D9's mid-tier default) |
| Backups | $0 — pulled to the Mac |
