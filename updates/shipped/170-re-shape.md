# 170 — Re-shape: a Goal changed, so ask whether to re-shape

Status: ready-for-agent (after 169 merges)
Batch: goal-shaping agent, slice 5 of [165](165-the-goal-shaping-agent.md).
Term: **Re-shape** in `CONTEXT.md` (and its place in **Check-in** / **Inbox**).

## Why

When a Goal is created, achieved, missed or extended anywhere other than the
agent's own conversation, what served it may now be stale — "you closed your
cut, and four Allowances still enforce it." A **Re-shape** is the question
that notices. It is a **Check-in question** ranked by Stake, or an **Inbox**
item when it loses the cap — never a push of its own (LVTM-0015), never timed
by the model (TIQ-0003), and it carries no draft: it tells you to go ask.

# Implementation spec

## Facts from the code

- Check-in questions are `notifier_ops.stake.Candidate`s gathered in
  `notifier_ops/checkin.py::_eligible_candidates`, deduped through
  `notifications_sent` (`was_sent`/`record_sent`), ranked by
  `rank_candidates` (tier first, then `secondary_sort` largest first), capped
  at three. Answers arrive as `checkin:<kind>:<table>:<id>:<period_start>:<arg>`
  and route through `notifier_ops/answers.py::_HANDLERS`.
- The events are already in the data: `goal.created_at`, `goal.achieved_at`,
  `goal.missed_at`, and `goal_extension` rows. **Nothing new is stored** —
  a Re-shape is derived (LVTM-0006).
- A Goal made by an applied Change set has a `change_set_line` with
  `kind = 'goal_create'` and `applied_entity_id` = the Goal's id.

## Decisions

- **D1. Candidates — `notifier_ops/reshape_candidates.py`.**
  `reshape_candidates(conn, today) -> list[Candidate]`: one per Goal
  lifecycle **event** in the last 14 days (`created`, `achieved`, `missed`,
  `extended` — each extension row its own event) that happened **after the
  most recent Change set's `created_at`** (any status: a proposal after the
  event means you already went and asked), **excluding** a `created` event for
  a Goal that an applied `goal_create` line made. Event dates read in Pacific
  (`core.periods`), as `core/liveness.py` does for UTC timestamps.
  - `kind = "reshape"`, `tier = Tier.PREVENT`, `entity_table = "goal"`,
    `secondary_sort = (-1, event_ordinal)` so it ranks after every Review in
    the same tier.
  - Question: `"Driver's licence" was achieved — re-shape what served it?`
    (`was created` / `was missed` / `was extended to 2027-04-01`).
  - Dedupe key: `("reshape", goal_id, event date ISO)`; one event is asked once.
  Added to `_eligible_candidates`.
- **D2. Answers.** Two buttons: `ask` → reply `Open your Life View agent and
  say: re-shape around "Driver's licence".` and `later` → `OK — it stays in
  your Inbox for 14 days.` Neither writes anything. Register `reshape` in
  `_HANDLERS`; the keyboard builder for the question mirrors the Review's.
- **D3. Inbox.** `GET /change-sets/reshapes` → the same candidates that are
  still within 14 days and not superseded by a later Change set (no
  `was_sent` filter — the Inbox shows what is open, not what was pushed),
  each `{goal_id, goal_name, event, event_date, question}`. The Inbox lists
  them under the Check-in questions with the line "Ask your agent to
  re-shape" (no button that drafts anything).
- **D4. Agent context.** `GET /change-sets/context` gains `reshapes`, the
  same list, and `mcp_server/instructions.md` adds one line: if `reshapes`
  is non-empty, mention them at the start of the conversation.

## Tests

- pytest: each event kind yields a candidate with the right question; an
  event before the latest Change set yields none; a Goal created by an
  applied `goal_create` yields no `created` candidate (but its later
  `achieved` does); events older than 14 days yield none; a sent candidate
  is not re-sent (dedupe); ranking puts a Re-shape after a Review and after
  repair/exit tiers as the enum orders them; both answers reply and write
  nothing (row counts unchanged); the Inbox route and context field.
- Playwright: Inbox shows a Re-shape row (mocked route).

**Mutation proofs:** drop the "after the latest Change set" filter; drop the
applied-`goal_create` exclusion; give Re-shape `secondary_sort` above
Reviews; make `ask` write a Change set.

Gate: `scripts/verify-all` green.

## Out of scope

Drafting anything from a Re-shape (the agent runs in your client); history,
Program and system lines (6–8).

## Comments

**2026-12-07 — accepted by the orchestrator at `62a7bec`.** Implementer's
`verify-all` PASS 52 rows (`.verify-runs/verify-all-2026-12-07T10-06-18Z.txt`).
Its first mutation pass failed to restore (a backup path collided with a
directory) and it reverted by hand; checked: the committed `core/reshapes.py`
and `notifier_ops/reshape_candidates.py` carry the real filter, exclusion and
`(-1, …)` sort. Re-verified: full pytest `4988 passed, 19 skipped`, ruff clean;
the sort mutant re-run by hand (2 red), restored green.

Departures accepted: the derivation lives in `core/reshapes.py` (shared by the
Check-in, the API and the agent context); a bare `achieved_at`/`missed_at` date
counts from that day's Pacific midnight; same-day events on one Goal collapse to
one question (the dedupe key would otherwise crash `record_sent`).

⚠️ Found in passing, pre-existing: `CONTEXT.md`'s **Inbox** says it holds the
Check-in questions that lost the cap (Backfill, Overdue, Review), but the
Inbox page lists none of them — only Re-shapes now. Not this ticket's to fix.
