# 168 — The MCP server: the agent reads, and proposes

Status: ready-for-agent (after 167 merges)
Batch: goal-shaping agent, slice 3 of [165](165-the-goal-shaping-agent.md).
Builds on 166 (`core/change_sets/`) and 167 (`api_routes/change_sets.py`).
Decisions: [LVTM-0042](../../docs/adr/0042-the-agent-proposes-only-the-app-applies.md).

## Why

The agent lives in Claude desktop. It needs to read your Goals, commitments and
how well you actually keep them, and to propose a Change set. LVTM-0042: the
MCP server is a **thin client of the HTTP API**, never opens `lifeview.db`, and
has **no apply tool**.

# Implementation spec

## Decisions

- **D1. No new dependency.** The server is hand-rolled MCP over **stdio**
  (newline-delimited JSON-RPC 2.0) in `mcp_server/` — `initialize`,
  `notifications/initialized`, `tools/list`, `tools/call`, `ping`; unknown
  methods answer JSON-RPC error `-32601`. It uses `httpx` (already a
  dependency). Protocol version: answer the client's requested
  `protocolVersion` if it is one of `2025-06-18`, `2025-03-26`, `2024-11-05`,
  else `2025-06-18`. Logging goes to **stderr only** (stdout is the protocol).
  Entry point: `python -m mcp_server` from the repo root.
- **D2. Config.** `LIFEVIEW_API_URL` (default `http://127.0.0.1:8000`) and
  `LIFEVIEW_WEB_URL` (default = the API URL; the SPA is served by `api.py`),
  read at startup; a non-http(s) URL fails fast with a stderr message.
- **D3. Agent read API — `GET /change-sets/context`** (new route in
  `api_routes/change_sets.py`, read-only, `today` = Pacific today). One payload
  with everything the agent reasons from, all **folded by existing core
  functions** (no new derivations stored):
  - `areas`: id, label.
  - `goals`: id, name, area, kind, target_date / review cadence, measure
    (unit, kind, start, target, current if measured), status, linked habit /
    allowance / task ids, weight.
  - `habits`: id, name, area, current schedule (kind + days or n/week),
    weight, current streak, Best, and the **last 8 closed periods** as counts
    `{met, missed, paused}` plus the list of outcomes oldest→newest — the
    adherence the agent must cite.
  - `allowances`: id, name, area, direction, period, unit, current bound,
    weight, current streak, Best, last 8 closed periods the same way.
  - `open_tasks`: id, body, area, due date, linked goal ids.
  - `pending_change_set`: as `GET /change-sets/pending`.
  - `applied_change_sets`: the last 10 applied/partial sets with each line's
    kind, reason, reason source and `shown_impact`.
  Find the period-outcome folds in `core.habit_streak`/`core.habit_log` and
  `core.allowance_log.period_outcomes_for`; reuse, do not reimplement.
- **D4. Propose route — `POST /change-sets`** body
  `{summary, lines: [{kind, payload, reason, reason_source}]}` → 201
  `{id, lines: [{position, shown_impact}]}`; a `ChangeSetRefused` → 422
  `{position, message}`. This is a proposal (166 D6), not an approval; the
  167 no-approve-route tests must still pass.
- **D5. Kinds route — `GET /change-sets/kinds`**: for each `LineKind`, its
  payload fields with type, required/optional, allowed enum values, and
  whether the field may be a `{"line": N}` reference — generated from
  `core/change_sets/lines.py`'s dataclasses, not hand-written, so it cannot
  drift.
- **D6. Tools** (`mcp_server/tools.py`), each a thin HTTP call:
  - `get_life_view_context` → `GET /change-sets/context`.
  - `get_line_kinds` → `GET /change-sets/kinds`.
  - `propose_change_set(summary, lines)` → `POST /change-sets`. On 201 the
    tool result lists each line's impact and ends with "Review and approve at
    {LIFEVIEW_WEB_URL}/changes, then tap ✅ in Telegram." On 422 the result is
    `isError: true` with "Line P refused: message — revise and propose again."
  - `get_pending_change_set` → `GET /change-sets/pending`.
  - `discard_pending_change_set` → `POST /change-sets/{id}/discard`.
  **No tool approves, deselects or requests approval.** A test asserts the
  tool list is exactly these five.
- **D7. Server instructions** (the `instructions` field of `initialize`'s
  result, in `mcp_server/instructions.md`, loaded at startup). They state
  LVTM-0042's rules in plain words: you propose, the user approves in Life
  View and Telegram; every line's `reason` must quote a figure from
  `get_life_view_context` (`reason_source: "log"`) or the user's own words in
  this conversation (`"chat"`), never outside knowledge — ask instead; prefer
  Supersede over archive-and-recreate and say when a line ends a streak; a
  schedule-kind switch, an Allowance's direction or period cannot be edited
  (archive and create); call `get_line_kinds` before the first proposal;
  never set a lifting load. Keep it under 60 lines.
- **D8. Errors.** API unreachable → tool result `isError: true` "Life View is
  not reachable at {url}". Any non-2xx other than 422 → `isError` with the
  status and body's `detail`.

## Tests

- pytest, protocol: drive `mcp_server` in-process over a pipe pair (or as a
  subprocess) — `initialize` returns `serverInfo`, `capabilities.tools`, and
  the instructions; `tools/list` lists exactly the five tools with JSON
  schemas; an unknown method → `-32601`; nothing but JSON-RPC on stdout.
- pytest, tools: against the real FastAPI app via `httpx` with an ASGI
  transport (or `TestClient`) on a temp DB: context reflects a seeded Habit's
  streak and last-8 outcomes; propose returns impacts and the review URL;
  a refused set → `isError` naming the line; discard works; unreachable API →
  `isError`.
- pytest, routes: `/change-sets/context`, `/kinds` (every `LineKind` present;
  a reference-capable field flagged), `POST /change-sets` 201/422.
- The 167 no-approve-route tests still pass, and a new test asserts
  `mcp_server/` never imports `sqlite3`, `core.db`, or `core.change_sets.approve`.

**Mutation proofs:** add a sixth tool that calls approve → the exact-five test
fails; `mcp_server` opens `lifeview.db` → the no-sqlite test fails; `/kinds`
drops a kind → its test fails; `propose` tool ignores 422 → the refused test
fails.

Gate: `scripts/verify-all` green.

## Out of scope

Installing the server into Claude desktop's config (the orchestrator asks the
user first); Standing facts (slice 4); Re-shape (5); history, Program and
system lines (6–8).

## Comments

**2026-12-06 — accepted by the orchestrator at `e41a2d5`.** Implementer's
`verify-all` PASS 52 rows (`.verify-runs/verify-all-2026-12-07T06-32-00Z.txt`);
a real stdio smoke against a scratch instance (initialize, tools/list, context,
one accepted and one refused proposal; the scratch DB held one pending set and
no applied rows). Re-verified: full pytest `4946 passed, 19 skipped`, ruff
clean; the no-database mutant re-run by hand (2 red), restored green;
`instructions.md` read.

Departures accepted: `discard_pending_change_set` takes the set id (never
discards a set the agent did not see); whole-set refusals read "The set
refused: …"; the tool schema offers `reason_source` `log`/`chat` until 169
adds `standing_fact`; the pending view moved into core as `pending_view` so
the screen and the context read the same thing.
