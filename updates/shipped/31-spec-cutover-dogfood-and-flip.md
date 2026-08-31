# 31 — Spec: Cutover — pre-dogfood setup, the 14-day window & the flip

Status: ready-for-agent
Type: spec
Phase: 10 of 10 — the last

Blocked by: [30 — The notifier](./30-spec-notifier-pushes-stake-motivation.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md).
Governing ADRs: [LVTM-0005](../../docs/adr/0005-single-vps-sqlite-tailscale.md),
[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md);
inherited **TIQ-0001**, **TIQ-0004**.
Full decisions: [08 — Migration & phased cutover](../shipped/08-migration-phased-cutover-plan.md).

## Problem Statement

Task_IQ is a **live system holding real data that is still being used**. A
cutover that loses a week of capture, or that leaves two bots quietly competing
for the same messages, costs trust in a tool whose entire value is that
capture never fails.

The ticket was written as a data-engineering problem — a column mapping, an
importer, an id-sequence hazard, a per-row classification cost — and ⚠️ **most
of it dissolved when the live Sheet was actually read**: 66 rows, **54 of them
dead**, and ⚠️ **no completion date on any of them**, so no history was
derivable at any price.

What remains is not an import. It is a **trust problem**: how do you know the
new system is good enough to stop using the old one?

## Solution

⚠️ **The new database starts truly empty** (LVTM-0016) — six seeded Areas plus
`Unsorted`, nothing else. **No importer exists or should be written.**

The cutover is a **fixed 14-day dogfood period** on a fully-built v1, ending in
a single flip, with the old bot kept afterward as a permanent hot standby.

## User Stories

1. As the single user, I want to keep capturing throughout the cutover, so that
   no thought is lost while systems change.
2. As the single user, I want the old bot to survive a reboot, so that a VPS
   restart does not silently end my safety net.
3. As the single user, I want the new bot on its own token, so that the two
   never fight over the same messages.
4. As the single user, I want two visibly distinct bots, so that I can never
   text the wrong one without noticing.
5. As the single user, I want backups running before my first real write, so
   that dogfood data is protected from day one.
6. As the single user, I want the old digest silenced when dogfood starts, so
   that I can actually judge the new Check-in.
7. As the single user, I want a fixed 14-day window, so that the gate is a
   duration rather than an argument with myself.
8. As the single user, I want Items going to **both** bots during dogfood, so
   that capture has a fallback while I am still testing.
9. As the single user, I want Goals, Habits, Allowances, Entries and Readings
   in the **new** bot only, so that I am not maintaining two half-systems.
10. As the single user, I want to know which operations have no rollback, so
    that I go in with my eyes open.
11. As the single user, I want to evaluate the Check-in and Last Call against a
    silenced old bot, so that the comparison is clean.
12. As the single user, I want one flip rather than a staged migration, so that
    there is a single moment I can name.
13. As the single user, I want the old bot kept alive afterward, so that
    rollback is resuming a chat rather than a redeploy.
14. As the single user, I want monthly things validated in the wild, so that a
    14-day gate is not asked to test a 30-day cycle.
15. As the single user, I want no Task_IQ row imported, so that the new system
    is not seeded with a history it cannot honestly represent.
16. As the person running this, I want the dogfood clock's reset rule left to
    judgment, so that a trivial hiccup does not restart two weeks.

## Implementation Decisions

### There is no migration

- ⚠️ **No Task_IQ row is ever imported. No migration script exists or should be
  written** (LVTM-0016).
- **The reason is not convenience.** Task_IQ **never recorded a completion
  date**, so no streak, no heatmap **Mark** and no **Forgone** figure was
  derivable from it *at any price*. Importing rows would manufacture a history
  that never happened.
- ⚠️ **Three earlier hazards are void** and must not be re-introduced:
  - the `Category → Area` mapping table — **no mapping occurs**;
  - the `sqlite_sequence` bump — **there are no migrated ids to bump past**;
  - the per-row classification cost for the `Other` pile — that pile is **four
    rows**, two deleted, and the live two are `test123` and a landlord's phone
    number.
- **What survives is the *rename's* rationale only**: `Category` stays live on
  the Sheet holding a different eight-value list throughout, which is why
  `Area` does not share its name.
- The generalised rule: **the whole database starts empty**, not just the
  economy. Backfilling would price history at day-one rates and manufacture
  something that never happened.

### T−1 — pre-dogfood setup

A checklist, not a design problem:

```
· Task_IQ under launchd — survives reboot
· Task_IQ's scheduler DELETED — 3 lines; every handler stays intact
    app.job_queue.run_daily(send_digest, ...)
    reminders.rebuild(app.job_queue)
· New bot on its OWN token, on the VPS, Tailscale-only
· Backups running BEFORE the first write
· Motivation library seeded
· Two bots given distinct names + avatars
· DB: 6 seeded Areas + Unsorted. Nothing else.
```

⚠️ **Two gate-ordering corrections that earlier drafts got wrong:**

- **The old Digest is silenced at dogfood *start*, not at the flip.** The new
  Check-in *cannot be evaluated* while a competing digest fires, and that
  evaluation is the entire purpose of the window. Silencing late blinds the
  gate to the one thing it exists to judge.
- **Backups run from dogfood day one, not from the flip.** The rule is *before
  the first write*, and the **dogfood window's data is kept, not rehearsed**.

### T+0 → T+14 — the dogfood window

```
Items                                    → BOTH bots
Goal / Habit / Allowance / Entry / Reading → new bot only  ⚠️ no rollback
Check-in / Last Call / Reminder           → evaluated against a silenced old bot
```

- ⚠️ **The gate is a fixed dogfood period, not a parity check.** There is no
  feature-comparison checklist to satisfy — the old system has no goals,
  habits, allowances or streaks to compare against. **Two weeks of real use is
  the evidence.**
- ⚠️ **Operations on the new entities have no rollback**, because the old
  system has nowhere to put them. Enter the window knowing this.
- **Whether the clock resets on a failed window is left to judgment**: reset it
  for anything that invalidates the evidence gathered, continue otherwise.
  ⚠️ Deliberately **not locked in advance**.

### T+14 — the flip

- **Stop double-texting.** The new bot becomes the sole capture surface.
- **The old bot becomes a hot standby**, capturing if texted, ⚠️ **forever**.

### Afterward

- ⚠️ **Task_IQ is supervised and kept indefinitely** — this is **permanent**,
  not "until each phase is trusted". Rollback is *a chat you resume texting*
  with zero code change.
- **The recorded cost of that choice:** a permanent silent no-op. A misdirected
  text lands in an abandoned Sheet and is answered with a receipt that ⚠️ **looks
  exactly like success**. Mitigated **only** by the two bots having distinct
  names and avatars — which is why that checklist item is not cosmetic.
- ⚠️ **The monthly Allowance close and the coaching note are validated in the
  wild rather than at the gate**, because a 14-day window cannot test a 30-day
  cycle. Expect the first month-end to be the real test.

## Testing Decisions

**What makes a good test here:** most of this phase is operational rather than
code, so the "tests" are **verifiable preconditions and observations**, not
assertions in a suite. The few genuine code assertions are about what must
*not* exist.

- ⚠️ **The empty-start assertion:** on a fresh deploy, the database contains
  **exactly** six seeded Areas plus `Unsorted` and **zero** other rows. Assert
  in code, in CI, so it cannot regress.
- ⚠️ **The no-importer assertion:** grep-level check that **no Sheets client,
  no `Category` mapping table and no import path exists** anywhere in the repo.
- **Backup restore drill** — run before dogfood day one, not after: take a
  snapshot, restore it to a scratch location, and confirm a logically identical
  dataset. ⚠️ This is a gate item, not a nice-to-have.
- **Reboot drill** — restart the VPS and confirm both bots come back under
  launchd, and that ⚠️ **the old bot's scheduler stays deleted**.
- **Token isolation** — confirm the two bots hold different tokens and that
  ⚠️ only one long-poll consumer exists per token.
- **Distinct identity check** — confirm the two bots are visually
  distinguishable in the Telegram client, since this is the *only* mitigation
  for the permanent silent no-op.
- **Dogfood observations**, recorded daily rather than asserted: did the
  Check-in arrive in its window and fit one screen; did the Last Call fire only
  when something would close un-met; did any gauge disagree with a receipt; did
  any Entry land unplaced.
- ⚠️ **The month-end observation**, after the flip: the first monthly Allowance
  close and the first coaching note, since neither is reachable inside a 14-day
  window.

## Validation gate — the last one

The flip does not happen until all hold:

- [ ] All nine preceding phase gates passed.
- [ ] Fresh DB contains exactly 6 Areas + `Unsorted` and nothing else.
- [ ] No importer, Sheets client or mapping table exists in the repo.
- [ ] Backups ran from dogfood day one; a restore drill succeeded.
- [ ] Task_IQ under launchd, surviving a reboot, with its scheduler deleted.
- [ ] The old Digest was silenced at dogfood **start**.
- [ ] Two bots, two tokens, distinct names and avatars.
- [ ] 14 days elapsed with no failure invalidating the evidence.

⚠️ **After the flip, one item stays open by design:** the first monthly
Allowance close and coaching note are validated in the wild.

## Out of Scope

- **Any importer or data mapping.** ⚠️ Permanently — writing one reopens
  LVTM-0016.
- **Decommissioning Task_IQ.** It is kept indefinitely.
- **Archiving the Task_IQ repo.** Resolved: kept, supervised, indefinitely.
- **Reading the live Sheet again.** ⚠️ It was read once on 2026-08-29 and the
  findings are recorded. **There is no remaining reason to read it.**
- **A parity checklist against the old system.** The gate is duration, not
  feature comparison.
- **Any Google dependency**, including reinstating Calendar to ease cutover.

## Further Notes

⚠️ **The lesson worth recording for whoever runs this.** This ticket arrived
carrying more accumulated warnings than any other on the map — every earlier
phase had added one. **Reading the actual data dissolved most of them before
the design work started**: 54 of 66 rows dead, the expensive `Other` pile four
rows long, one mapping value with zero rows behind it.

The remaining risk is not technical. It is that **the hot standby looks exactly
like success when you text it by mistake** — an abandoned Sheet answering with
a confident receipt. That failure has no code fix, only the two-avatar
mitigation, so treat that checklist line as load-bearing rather than cosmetic.

⚠️ **What TIQ-0001 was owed, and how it was paid.** The Sheet's phone-native
visibility is replaced by the web UI over Tailscale; its manual-edit fallback
splits into the web UI for normal corrections and `sqlite3` over SSH for when
the app itself is broken; its free durability becomes the nightly pulled
snapshot. **One regression is recorded rather than solved:** the Sheets app
cached offline. The offline cache covers `Today` and the app shell only —
`Growth` and the Area pages stay dark, on the grounds that the Check-in already
carries the day ahead, at-risk streaks and the coaching note into a chat that
works without Tailscale.
