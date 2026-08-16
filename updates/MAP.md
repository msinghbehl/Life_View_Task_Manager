# Wayfinder Map: Life View Task Manager

## Destination

A complete, build-ready spec for Life View Task Manager v1 — covering the
new backend & data model (replacing Google Sheets), the categorization
scheme (tasks vs. long-standing to-dos vs. goals vs. habits/streaks), the
streaks & urgency-countdown mechanics, the domain-specific views (Fitness,
Financial, Professional, Daily) plus a main dashboard, the calendar/heatmap
completion view, the evolved notifications/motivational-nudge system, and
the phased migration/cutover plan from Task_IQ — **including UI mockups for
each view** as part of "done." Ready to hand off to implementation.

## Notes

- **Single personal use only.** No multi-user, collaboration, or sharing
  features — confirmed out of scope for this effort (see below).
- **Predecessor**: Task_IQ (sibling repo, `../Task_IQ`) — a working Telegram
  bot that captures tasks/ideas/notes and stores them in a Google Sheet.
  Read its `CONTEXT.md` and `docs/adr/` before deciding anything touching
  migration or the capture surface — ADR-0001 (Sheets as datastore) is being
  explicitly superseded by this effort, but ADR-0004 (soft-delete only,
  stable non-reused IDs) and ADR-0003 (no LLM-decided notification timing)
  are load-bearing decisions to explicitly carry forward or explicitly
  reopen, not silently drop.
- **Capture surface stays split**: Telegram bot remains the primary fast
  capture channel (text/voice); the web UI is for viewing, organizing, and
  managing what's captured, plus manual entry where a form beats a chat
  message (e.g. setting up a new goal with a target date).
- **Migration is a phased cutover**, not a big-bang rewrite. Task_IQ keeps
  running until each phase is trusted.
- **Stack default** (per workspace conventions, confirm/override via the
  Backend & Data Architecture ticket): Python backend, TypeScript/JavaScript
  frontend.
- Skills every session should consult: `/grilling` + `/domain-modeling` for
  the grilling tickets; `/prototype` for the mockups ticket (and the
  anti-template design-quality standard in the user's global web rules —
  avoid generic dashboard-by-numbers layouts).

## Decisions so far

_(none yet — no tickets resolved)_

## Not yet specified

- Exact per-view widget/interaction depth (specific dashboard metrics,
  exact heatmap interactions) — graduates once
  [02-web-ui-views-spec](../updates/backlog/05-web-ui-views-spec.md) resolves.
- Data-migration script mechanics (Sheets → new DB) — graduates once
  [03-backend-data-architecture](../updates/backlog/03-backend-data-architecture.md)
  resolves; will likely fold into the Migration & Phased Cutover ticket.
- Whether/how the Task_IQ repo itself is archived or kept after full
  cutover — low priority, revisit once migration is underway.

## Out of scope

- Multi-user / collaboration / sharing features — this stays single
  personal use only (confirmed by the user while charting this map).
