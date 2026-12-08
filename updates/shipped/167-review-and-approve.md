# 167 — Review a Change set on the web, approve it in Telegram

Status: ready-for-agent
Batch: goal-shaping agent, slice 2 of [165](../shipped/165-the-goal-shaping-agent.md).
Builds on [166](166-change-set-core.md) (`core/change_sets/`). Decisions:
[LVTM-0042](../../docs/adr/0042-the-agent-proposes-only-the-app-applies.md).

## Why

166 can propose, deselect and approve a Change set, but only from Python. This
slice gives it the two surfaces LVTM-0042 names: a **web screen that reviews**
(every line, its impact, its reason and source, a deselect toggle) and a
**Telegram ✅ that approves**, with **no HTTP route that approves**.

## Flow (decided 2026-12-06)

1. A pending set exists (proposed by the agent in slice 3; by a test or the
   seed script here). The **Inbox** shows "A Change set awaits review" → `/changes`.
2. `/changes` lists the lines. You deselect any. You press **Approve in Telegram**.
3. That records an **approval request** carrying a **fingerprint** of exactly
   what the screen showed (selected positions + their shown impacts).
4. The bot's poll loop sends the request as a reply: summary, line count,
   ✅ Approve / ✗ Discard. It is the Receipt to your own action, not a push.
5. ✅ approves only if the fingerprint still matches; otherwise "changed since
   you sent it — send it again from the review screen".

# Implementation spec

## Facts from the code

- `bot_transport/callbacks.py::handle_callback_query` routes by callback-data
  namespace **before** the in-memory `state.PENDING` (ticket 99), and Task
  buttons are answered **statelessly from the DB** (`answer_task_button`,
  ticket 74). Change set buttons are stateless too: a restart must not lose them.
- Web→bot handoff already exists as a DB queue the bot drains
  (`coaching_note_regen_queue`, migration 0016). Same shape here.
- `bot.py::run_forever` loops on `getUpdates` (~30 s long-poll) and calls a
  throttled notifier tick; the request drain runs on **every** iteration (one
  cheap indexed query), outside the notifier throttle.
- `api_routes/inbox.py` serves the Inbox's queues; `web/src/components/inbox/InboxPage.tsx`
  renders them. The visual language is LVTM-0036 (dusk glass).

## Decisions

- **D1. Migration `0047_change_set_approval_request.sql`** (append-only once
  shipped): `change_set_approval_request(id, change_set_id FK, fingerprint TEXT
  NOT NULL, requested_at TEXT NOT NULL DEFAULT (UTC ISO now), sent_at TEXT NULL,
  answered_at TEXT NULL)`, index on `sent_at`.
- **D2. Fingerprint — `core/change_sets/requests.py`.** `selection_fingerprint(change_set)`
  = SHA-256 hex of canonical JSON of `[(position, shown_impact)]` for the
  **selected** lines, in position order. Deselecting a line or a moved impact
  (166 D8 rewrites `shown_impact`) changes it.
- **D3. Requests.** `request_approval(conn, set_id) -> int` (set must be
  pending; stores the current fingerprint); `unsent_requests(conn)`;
  `mark_sent(conn, request_id)`; `answer_request(conn, request_id, action, today)
  -> str` where action is `approve` or `discard`. `answer_request` loads the
  request; if already answered → "Already answered."; if its set is not
  pending → "That Change set is no longer pending."; if
  `selection_fingerprint(current) != request.fingerprint` → "Changed since you
  sent it — send it again from the review screen." (nothing written). Else
  `approve` calls `approve_change_set(conn, set_id, today, Source.BOT)` and
  renders the result: `Applied` → "Applied N lines."; `ImpactsChanged` →
  "Impacts moved since you reviewed — review again on the screen."; `Refused`
  → "Refused: line P — message"; `PartiallyApplied` → "⚠️ Applied lines …;
  line P failed: message. The rest were not applied." `discard` calls
  `discard_change_set`. Both stamp `answered_at`. Pure core; returns text.
- **D4. Bot — `bot_ops/change_set_approval.py`.**
  `send_requested_approvals(conn, sender)`: for each unsent request, send
  `"{summary}\n{n} lines selected. ✅ approves exactly what the screen showed."`
  with buttons `cs:approve:<request_id>` / `cs:discard:<request_id>`, then
  `mark_sent`. A send failure leaves it unsent (retried next loop), logged,
  never raised into the poll loop. Wire the call into `bot.py`'s loop and the
  `cs:` namespace into `handle_callback_query` **before** `state.PENDING`,
  answering via `answer_request` with `today_pacific()`.
- **D5. API — `api_routes/change_sets.py`.** Read and review only:
  - `GET /change-sets/pending` → `null` or `{id, summary, created_at, lines:
    [{position, kind, reason, reason_source, selected, shown_impact}],
    approval_requested: bool}`.
  - `PUT /change-sets/{id}/lines/{position}/selected` body `{selected: bool}`.
  - `POST /change-sets/{id}/approval-request` → `202 {request_id}`.
  - `POST /change-sets/{id}/discard`.
  Errors are 400/404 with the core message. ⚠️ **No route approves.** A test
  walks `api.app.routes` and asserts no path contains `approve` other than
  `approval-request`, and a test asserts no module under `api_routes/` imports
  `approve_change_set` or `answer_request`.
- **D6. Inbox.** The Inbox shows one item when a set is pending: its summary,
  line count, "Review →" to `/changes`. Reuse the Inbox's existing composition
  (read how `InboxPage` gets its queues; add to that, not beside it).
- **D7. Web — `/changes`, `web/src/components/changes/ChangeSetReview.tsx`
  (+ `web/src/lib/changeSetsApi.ts`).** Mobile-first, dusk glass:
  - Heading: the summary; under it "N of M lines selected".
  - One row per line: the **impact** as the primary text (it is the computed,
    trustworthy part), the kind as a small label, the **reason** with a source
    tag — `your log` / `you said` / `standing fact` — and a toggle that deselects.
    A deselected row dims; nothing is hidden.
  - Footer button **Approve in Telegram** (disabled with 0 selected). After
    a 202: "Sent to Telegram — tap ✅ there." A second press sends again.
  - A **Discard** text button, confirmed in-page.
  - Empty state: "Nothing awaiting review."
  Files < 300 lines; split the row into its own component.

## Tests

- pytest: fingerprint changes on deselect and on a moved impact; `answer_request`
  for every branch (applied, impacts moved, refused, partial via monkeypatch,
  stale fingerprint writes nothing, already answered, not pending, discard);
  `send_requested_approvals` sends once and marks sent, and leaves a failed
  send unsent; the callback handler routes `cs:` before `state.PENDING` (a
  `cs:` tap with an empty `PENDING` still answers); API routes; the two
  no-approve-route tests.
- Playwright (MSW): `/changes` renders lines, deselect dims a row and updates
  the count, Approve in Telegram posts and shows the sent state, empty state;
  a visual spec at the standard sizes, both themes; Inbox shows the item.
- `verify-lifeview` journey `change-set-review.mjs`: seed a pending set on the
  scratch instance by calling `core.change_sets.store.propose_change_set`
  through the same seeding mechanism other journeys use (add a small
  `scripts/` helper if none fits), deselect a line in the UI, press Approve in
  Telegram, assert one `change_set_approval_request` row whose fingerprint
  matches the remaining selection. Then call `answer_request(…, "approve")`
  from Python on the scratch DB and assert only the selected lines applied.

**Mutation proofs** (cmp-checked, each turns a named test red, restored):
1. `answer_request` skips the fingerprint comparison.
2. `send_requested_approvals` never calls `mark_sent` (sends twice).
3. Add `@router.post("/change-sets/{id}/approve")` calling `approve_change_set`.
4. The callback handler checks `state.PENDING` before the `cs:` namespace.
5. Over-aggressive: `answer_request` refuses every `approve`.

Gate: `scripts/verify-all` green; cite the `.verify-runs/` file.

## Out of scope

The MCP server (slice 3); friendlier unit suffixes in impact text; Standing
facts, Re-shape, history, Program and system lines (slices 4–8).

## Comments

**2026-12-06 — accepted by the orchestrator at `b7072b2`.** Implementer's
`verify-all` PASS 52 rows (`.verify-runs/verify-all-2026-12-07T06-00-13Z.txt`,
on the final tree before commit). Re-verified: full pytest `4923 passed, 19
skipped`, ruff clean; mutants re-run by hand — skip the fingerprint check
(`test_stale_fingerprint_writes_nothing` red), route `cs:` after
`state.PENDING` (5 red) — each restored green. Review-screen snapshot read.

Departures accepted: the no-approve-route test walks `app.openapi()["paths"]`
(`app.routes` holds opaque included routers in this FastAPI); plural "line(s)";
discard also needs a matching fingerprint; an answered request is spent for
every outcome; `approval_requested` is true only for an unanswered request
matching the current selection; Playwright mocks with `page.route`, not MSW;
`api.py`'s docstring trimmed to keep its 310-line pin.
