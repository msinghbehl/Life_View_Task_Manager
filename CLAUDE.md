# Life View Task Manager — Project Instructions

## What this is
A personal, single-user hub for tasks, long-standing to-dos, goals, and
habits/streaks — daily to-dos, work tasks, and life goals (fitness, finance,
professional) all in one place, with per-domain views and a main dashboard.
Successor to **Task_IQ** (sibling repo, `../Task_IQ`), which is a working
Telegram capture bot storing everything in a Google Sheet. This project
replaces that backend and adds goals/streaks/dashboards/views on top, via a
**phased cutover** — Task_IQ keeps running until each phase is trusted.

The live decision map for this evolution is [updates/MAP.md](./updates/MAP.md)
(built with the `/wayfinder` skill). Read it before picking up any ticket.

## Status
Pre-implementation. Currently working through the wayfinder map's tickets
(domain model, categorization, backend architecture, bot evolution, UI
& mockups, notifications, migration plan) before any code is written.
`CONTEXT.md`, `docs/adr/`, and `PLAN.md`'s real content get filled in as
those tickets resolve.

## Stack (default — confirm/override via the Backend & Data Architecture ticket)
- Python for backend/AI logic (matches Task_IQ and the workspace default)
- TypeScript/JavaScript for the web frontend
- Keep dependencies minimal — no over-engineering

## Conventions
- Secrets only in `.env` (gitignored); never hardcode. Validate at startup.
- No `print()`/`console.log()` in production runtime code.
- Enforce fixed enums at classification/validation boundaries — never write
  an off-list value to storage (this held in Task_IQ and should hold here).
- Files < 300 lines; split when larger.

## Issue board
Same folder-kanban convention as Task_IQ, overriding the workspace default
`.scratch/` convention — see [docs/agents/issue-tracker.md](./docs/agents/issue-tracker.md):
- `updates/backlog/` — not started.
- `updates/in-progress/` — being worked on.
- `updates/shipped/` — merged and verified.
- `updates/MAP.md` — the wayfinder map (canonical, load first).
- `updates/PRD.md` — the parent PRD, once one exists.

## Agent skills

### Issue tracker
Local markdown folder kanban under `updates/`. See
[docs/agents/issue-tracker.md](./docs/agents/issue-tracker.md).

### Triage labels
The five canonical default labels (needs-triage, needs-info,
ready-for-agent, ready-for-human, wontfix). See
[docs/agents/triage-labels.md](./docs/agents/triage-labels.md).

### Domain docs
Single-context — one `CONTEXT.md` + `docs/adr/` at the repo root, once they
exist. Predecessor domain language lives in Task_IQ's own `CONTEXT.md` +
`docs/adr/`. See [docs/agents/domain.md](./docs/agents/domain.md).
