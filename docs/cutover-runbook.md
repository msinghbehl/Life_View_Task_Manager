# Cutover runbook (ticket 31, phase 10 of 10)

This is the operational checklist for the last phase. Unlike phases 1–9,
this one is not primarily code — it's real actions against a real VPS, a
real Telegram bot token, and a real 14-day period of actually using the
app. Nothing in this document was executed by an agent; it is the
checklist you (the single user, and the person running the cutover) work
through by hand, in order. The two things that *could* be asserted in
code — the empty-start guarantee and the no-importer guarantee — are
implemented and passing as real tests: `tests/test_cutover_empty_start.py`.

Full rationale for every decision below lives in
[updates/shipped/31-spec-cutover-dogfood-and-flip.md](../updates/shipped/31-spec-cutover-dogfood-and-flip.md)
and [updates/shipped/08-migration-phased-cutover-plan.md](../updates/shipped/08-migration-phased-cutover-plan.md).
This runbook is the checklist form of those; if anything here seems to
contradict them, the tickets are authoritative.

⚠️ **Starting from scratch (no VPS yet, no tokens yet)?** Work through
[docs/provisioning-guide.md](provisioning-guide.md) first — it's the
step-by-step "how do I actually get a VPS / Tailscale / a bot token / an
OpenRouter key, and where do they go" guide. Come back here once every
T−1 box below is something you've actually done, not just read about.

## Before you start: read this once

- **There is no importer.** Task_IQ's Sheet was read once (2026-08-29),
  found to hold 66 rows with 54 dead and no completion date on any of
  them, and the decision was made once: nothing is imported, ever. Do
  not write one later either — see `tests/test_cutover_empty_start.py`'s
  `TestNoImporterExistsAnywhere` for what would need to start failing
  first.
- **The two-bot mistake has no code fix.** After the flip, Task_IQ stays
  running forever as a hot standby. A message sent to the wrong bot by
  mistake lands in an abandoned Sheet and gets a receipt that looks
  exactly like success. The *only* mitigation is that the two bots have
  visibly different names and avatars in your Telegram client — treat
  that checklist line below as load-bearing, not cosmetic.
- **Operations on new entities (Habit/Allowance/Goal/Entry/Reading) have
  no rollback during dogfood**, because Task_IQ has nowhere to put them.
  Go in knowing this.

## T−1 — before dogfood starts

Work through this in order. Nothing after this section should start
until every box here is checked.

- [ ] **Task_IQ is running under `launchd`** (or your VPS's equivalent
      supervisor), confirmed to survive a reboot. If it isn't already,
      set that up now, before touching anything else.
- [ ] **Delete Task_IQ's scheduler — three lines, nothing else.** Find
      wherever Task_IQ registers its digest and reminders (something
      shaped like `app.job_queue.run_daily(send_digest, ...)` and
      `reminders.rebuild(app.job_queue)`), delete those calls, and leave
      every other handler in that file untouched. This silences the old
      Digest *before* dogfood starts, not at the flip — the new Check-in
      cannot be fairly judged while a competing digest still fires, and
      that judgment is the entire purpose of the 14-day window.
      ⚠️ Confirm after a Task_IQ restart that the scheduler stays deleted
      (a redeploy or a stale build could silently restore it).
- [ ] **The new bot is on its own Telegram token**, provisioned via
      BotFather, distinct from Task_IQ's. Telegram allows exactly one
      long-poll consumer per token — this is a hard requirement, not a
      preference, or the two bots will fight over the same messages.
      Set `TELEGRAM_BOT_TOKEN` in the new bot's `.env` (see
      `.env.example` at the repo root) to this new token.
- [ ] **Give the two bots visibly distinct names and avatars** in
      BotFather (`/setname`, `/setuserpic`). This is the one and only
      mitigation for the permanent silent-no-op risk named above.
- [ ] **The new bot runs on the VPS, reachable only over Tailscale** — no
      public port, consistent with every other phase's "zero public
      ports" rule (LVTM-0005). Confirm `api.py` and `bot.py` are both
      running under a supervisor (`launchd`/`systemd`) on the VPS, and
      that the VPS's only network exposure is via `tailscale serve`.
- [ ] **Backups run before the first real write, not from the flip.**
      Wire `scripts/backup.py` (see `core/backup.py`) into a nightly
      cron/launchd job on the VPS *now*, before dogfood day one, so the
      dogfood window's own data is protected from day one — it is kept
      afterward, not rehearsed and discarded.
- [ ] **Run a restore drill before dogfood day one — this is a gate item,
      not a nice-to-have.** Take a snapshot with `scripts/backup.py`,
      restore it to a scratch location, and confirm the restored database
      is logically identical to the live one (see
      `tests/test_backup.py::test_restore_produces_a_logically_identical_dataset`
      for what "logically identical" means here — same check, run once
      for real against the real deployed database rather than a test
      fixture).
- [ ] **The Motivation library is seeded** with at least a handful of
      quotes/clips (`core/motivation.py`'s `add_quote`/`add_clip` — or
      just message the new bot `/quote <text>` and send it a clip
      directly, since that IS the add path per ticket 29) so the
      Check-in/Last Call trailer has real content from day one.
- [ ] **The database is freshly migrated and contains exactly six seeded
      Areas plus `Unsorted`, nothing else** — this is now an executable
      test (`tests/test_cutover_empty_start.py::test_fresh_database_contains_exactly_six_areas_plus_unsorted_and_nothing_else`),
      run it against the real deployed database file, not just in CI
      against a temp file, to confirm the actual VPS database matches.

## T+0 → T+14 — the dogfood window

Once every T−1 box above is checked, the window starts. During it:

| What | Where |
|---|---|
| Items (Task / Idea / Note) | **both** bots — capture has a fallback while you're still testing |
| Goal / Habit / Allowance / Entry / Reading | **new bot only** — no rollback, by design |
| Check-in / Last Call / Reminder | evaluated against the **silenced** old bot |

This is a fixed 14-day duration, not a feature-parity checklist — Task_IQ
has no goals, habits, allowances, or streaks to compare against, so there
is nothing to check off feature-by-feature. Two weeks of actually using
it is the evidence.

Record observations daily rather than treating them as pass/fail
assertions:

- [ ] Did the Check-in arrive inside its 08:00–11:00 window, and did it
      fit on one phone screen without scrolling to reach the buttons?
- [ ] Did the Last Call fire only on evenings where something would
      genuinely close un-met — never as a routine daily message?
- [ ] Did any gauge (a `RemainingGauge`, a streak) ever disagree with a
      receipt shown at write time? (It shouldn't — everything folds from
      the same log — but this is exactly the kind of silent disagreement
      the whole architecture exists to make impossible, so watch for it.)
- [ ] Did any Entry ever land unplaced, or get written against zero
      Allowances? (It can't, per `core/entries.py`'s own guard and
      `bot_ops`'s Entry-rule enforcement — but this is the single most
      important invariant in the whole system, so watch for it anyway.)

**Whether a bad day resets the 14-day clock is left to your judgment, on
purpose** — reset it if something invalidates the evidence you're
gathering (a real bug, a lost message, a confusing Check-in), continue
otherwise (a trivial one-off hiccup). This is deliberately not
locked in advance.

## T+14 — the flip

Once 14 days have elapsed with nothing that invalidated the evidence:

- [ ] **Stop double-texting Items to the old bot.** The new bot becomes
      the sole capture surface from this moment on.
- [ ] **Task_IQ becomes a permanent hot standby** — kept running,
      supervised, indefinitely. This is not "until trust is established,"
      it is forever. Rollback, if you ever need it, is resuming a chat
      with the old bot — zero code change, zero redeploy.

## After the flip

- [ ] **The first monthly Allowance close and the first coaching note are
      validated in the wild**, not at the gate — a 14-day window cannot
      exercise a 30-day cycle. Expect the first month-end after the flip
      to be the real test of both. Watch for: the monthly coaching note
      arriving in full on the 1st (replacing the quote in that day's
      Check-in trailer, per `notifier_ops/coaching.py`), and a monthly
      Allowance's period closing correctly at the calendar month boundary.
- [ ] Task_IQ stays supervised indefinitely — do not decommission or
      archive it. If a scheduled check-up ever finds it silently down,
      that's a real incident (the safety net is gone), not routine
      cleanup to skip.

## What this runbook does not cover

- **Provisioning the VPS itself, Tailscale setup, getting a Telegram bot
  token, or getting an OpenRouter key** — see
  [docs/provisioning-guide.md](provisioning-guide.md) for that,
  step by step, including exactly where each credential goes
  (`.env`, systemd unit files). This runbook assumes all of that is
  already done, per [LVTM-0005](adr/0005-single-vps-sqlite-tailscale.md).
- Any Task_IQ code changes beyond deleting the three scheduler lines
  above — Task_IQ's own capture logic stays untouched and running.
- Re-reading the Task_IQ Sheet. It was read once, on 2026-08-29; the
  findings are recorded in ticket 31 and there is no remaining reason to
  read it again.
