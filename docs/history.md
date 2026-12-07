# Life View — how it got here

Moved out of `CLAUDE.md` on 2026-11-01 (ticket 126, item 6), because
CLAUDE.md loads into every agent session and this is history. Links are
rewritten for this file's location; the text is otherwise unchanged.

## Status as of the end of the wayfinder map and stabilization
**Built, dogfooding, and past its first stabilization pass.** All twenty-one
map tickets resolved first (below), then all ten build phases shipped
(`updates/shipped/22`–`31`), then a from-scratch audit against every shipped
phase found and closed real defects — see "Post-launch stabilization" below
for what that pass found and fixed. The wayfinder map itself:

All twenty-one map tickets have resolved — domain model (01),
categorization (02), limits & allowances (10), backend & data
architecture (03), Telegram bot evolution (04), view grammar (05),
measured Goals (13), progression (09), notifications (07), migration
(08), area views (11), dashboard & heatmap (12), Check-in stake
ranking (14), versioning the counterfactual (15), backdating
vs. XP (16), UI mockups (06), forms, sheets & the correction
affordance (17), curation surfaces (18), **Growth in full (19)** and now
**the two Telegram message shapes (20)** — producing twenty-eight ADRs, a
settled stack, a settled capture surface, a settled view grammar, a settled
measure model, a settled XP economy, a settled notification surface
**including how its questions rank**, a settled cutover plan, **one Area
layout instead of six**, **two cross-Area screens instead of a dashboard**,
a history that **no longer rewrites itself when you retune a commitment**,
**no Ledger at all** — the economy having become a fold like everything else
derived — a settled visual language, a **named-but-secondary shape for the
correction affordance** — clarifying rather than amending
[LVTM-0025](./adr/0025-a-correction-differs-a-backfill-completes.md) —
**a sweep preview that shows its XP blast radius as a total plus a
per-group breakdown, and an un-previewable Telegram clip that bridges back
to Telegram instead of dead-ending** (18), **every surface of `Growth`
beyond the heatmap** — the merged panel drawn with a horizontal-scroll
window picker, Lost/Forgone differentiated by words rather than layout
alone, the Level as a milestone marker with no progress bar, a
version-stripped coaching archive, and one deliberate, scoped exception to
Sodium's restraint for the measured-Goal target-reached prompt (19), and now
**the Check-in and Last Call delivered as paired Telegram bubbles** — one
question per bubble with its own unambiguous keyboard, only the first
buzzing, facts and the quote riding a silent trailer that carries no
keyboard at all and so cannot look answerable (20), and finally **empty
states & the app shell (21)** — the cross-cutting pass drawn deliberately
last, once every other surface existed to check it against. It settled the
four empty/failure states as one small shared component (`--bad` widening
to cover a genuine technical failure, but never a routine one — unreachable
stays neutral and only names Tailscale), confirmed day one and a
two-of-seven-sections page both still read as designed rather than broken,
found there was nothing to design for the app shell's login screen because
[LVTM-0005](./adr/0005-single-vps-sqlite-tailscale.md) means there
isn't one, and sized the offline cache at exactly `Today` plus the app
shell chrome — `Growth` and the six Area pages stay dark without
Tailscale, since 07's Check-in already carries the day's essentials into
chat. **Every known correctness bug in shipped work is closed, and the map
has no open tickets and no unresolved fog.**

**The destination is reached**: a complete, build-ready v1 spec, including
UI mockups for every view — that spec is what phases 1–10 built. See
`PLAN.md` for where things stand now and what's still open.

### Post-launch stabilization (2026-09-05)

Once all ten phases had shipped and the app was actually running (host: a
Mac standing in for the VPS, per
[docs/provisioning-guide-mac.md](./provisioning-guide-mac.md)), a
from-scratch audit re-checked every phase against its own spec rather than
trusting prior "done" reports, followed by an adversarial review of every
fix the audit produced. Two real, user-reproduced bugs were the trigger:
a fully-created Habit/Allowance/Goal silently failing to persist, and a
voice note answered "✨ Saved to the Motivation library" instead of being
captured. Both are fixed; the pass also found and closed several bugs
nothing had yet reported:

- **A Task's `due_date` was a plain mutable column read by closed-period
  folds** — re-dating an overdue Task silently erased its Forgone XP and
  flipped its past heatmap Mark. Fixed with a version side-table
  (`core/task_due_dates.py`, migration `0017`), mirroring
  `habit_schedule_version`/`allowance_bound_version`.
- **`core.versions.resolve_as_of` broke ties toward the OLDER version** —
  two edits landing on the same boundary (routine: two Supersedes in one
  afternoon) kept the superseded value forever. This was shared code
  behind every version table (`xp_rate`, `entity_weight` included), so
  the blast radius was wider than the ticket that surfaced it.
- **A negative Entry amount could inflate `Remaining` past its own
  bound** — a $50 Cap with $20 spent, plus a `-$30` Entry, read as $60
  remaining. Guarded in `core/entries.py`, not the HTTP layer, since the
  bot's classifier writes Entries through the same function.
- **`POST /entities` could leak an orphaned entity** on a rejected
  Promote — each `core` create commits before the link is attempted, so
  a failing promote (already-Promoted source, wrong kind, ...) left a
  fully-created row behind. Fixed by validating the source before
  creating anything (`core.promote.validate_promotable_source`).
- **A hand-rolled Sheet focus trap could freeze Tab entirely** —
  disabled controls were included in the focusable list; `preventDefault`
  then blocked the browser's own recovery. Fixed in `web/src/components/ui/Sheet.tsx`.
- **Nine web-UI surfaces called routes that were never implemented**
  (`web/src/lib/gapApi.ts`'s own `NOT_YET_ON_SERVER` list) — Entries,
  Supersede/Correct/history, Habit backfill, Motivation curation, Inbox
  retry, the coaching archive, `lost`/`forgone`, overdue Goals, and Sweep
  (which had no backend at all). All now exist; see `api_routes/`.
- **`xp_high_water` correction routing and coaching-note regeneration**
  were each wired at only a few of their real call sites — a Correction
  that should lower the Level mostly didn't, and repairing a closed
  month never re-generated its coaching note. Both now route through
  shared hooks (`core/repair_hooks.py`) at every write path that can
  move history.
- **Sweep's own design was tightened against its stated risk.** Its
  candidate matching (a plain label substring — deliberately not a third
  LLM call site) is genuinely noisy, so selection is opt-**in** per item,
  never per group. Its `xp` figures are windowed (`SWEEP_WINDOW_DAYS =
  30`, carrying a `since` date), never a lifetime total — an earlier
  draft argued a one-shot preview was outside
  [LVTM-0012](./adr/0012-xp-is-windowed-growth-from-a-baseline.md)'s
  reach; that ADR pre-emptively refuses exactly that argument.
- **Voice capture was ported, as ticket 04 always specified but no phase
  actually did.** `bot_ops/transcribe.py` feeds a voice note into the
  identical capture path typed text uses; `bot.py` no longer routes it
  into the Motivation-clip branch.

**Known gaps this pass deliberately left open** (not oversights — each
needs a decision or its own scope):
- `GET/PATCH /motivation`'s `tags` field has no backing column at all;
  the route returns `tags: []` honestly and 501s a tags write rather
  than faking one.
- `POST /unclassified/{id}/retry` 501s by design — re-classification is
  an OpenRouter call, and only `bot.py` makes those today
  ([LVTM-0009](./adr/0009-bot-records-events-web-configures.md)).
  The Inbox's Retry button needs to bridge to Telegram instead, the way
  18 already does for an un-previewable clip.
- The notifier's Check-in dedupe records a candidate as sent *before*
  its Telegram bubble confirms — a partial send can lose a question
  forever rather than risk sending it twice. Documented, not fixed;
  which failure mode is worse is a product call.
- `bot.py` (402 lines), `core/items.py` (372), `core/allowance_log.py`
  (333), `core/habit_log.py` (325) and `core/sweep.py` (301) are over the
  300-line convention. Flagged, not split — the correctness-critical
  code in them is not obviously improved by a forced split right now.

