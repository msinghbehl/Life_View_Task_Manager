# LVTM-0002 — Stable never-reused IDs, and soft-delete only

Decided 2026-08-16 in
[01 — Domain model](../../updates/shipped/01-domain-model-task-goal-habit.md)
(D1, D14). Re-adopts Task_IQ's **TIQ-0004**, but the reasoning has changed and
that change matters.

Every Item, Goal and Habit gets a stable ID assigned at creation, never reused
and never changed. Deleting sets a status; the row stays.

## The original rationale does not survive migration

Task_IQ's soft-delete rule was load-bearing for one specific mechanical reason:
Sheet IDs were assigned `max(existing ID) + 1`, so removing the row holding the
max ID caused the next capture to **silently reuse** it, re-pointing every
stale reference at the wrong Item. That is a workaround for not having an ID
sequence.

A real datastore has a persistent sequence. **The ID-reuse argument therefore
disappears**, and a future session would be correct to notice it — and wrong to
conclude the guarantee can be dropped. Recording this explicitly so that
conclusion doesn't get drawn.

## Why it carries forward anyway

- **`Promote` preserves its source.** D14 has Idea → Task/Goal/Habit and
  Task → Habit leave the source Item at status `Promoted`, holding a link to
  what it became. Hard deletion breaks that chain and erases the history of how
  a commitment came to exist.
- **The append-only ledger assumes permanence.** [LVTM-0001](./0001-derive-dont-store-counters.md)
  derives XP by folding events that reference source entities. Deleting a Habit
  whose completions earned XP either orphans ledger rows or silently changes
  your level.
- **History is the product.** The calendar heatmap, `best_streak`, slip counts
  and the "what happened this week" feed are all retrospective. A tool whose
  motivational value comes from showing you what you did should not be able to
  forget.

## For the next engineer

- **[03 — Backend & data architecture](../../updates/backlog/03-backend-data-architecture.md)
  must supply the ID mechanism explicitly** — a real sequence per entity, not
  `max + 1` ported forward out of habit. Carrying the workaround across the
  migration would be the worst outcome: the cost with none of the reason.
- IDs are namespaced per entity (Item #142, Habit #9, Goal #7). Do not assume a
  single global ID space; do not display a bare number without its entity.
- Migrated Items must keep their **original Task_IQ IDs** — they are referenced
  by existing Calendar events and by the user's own memory. See
  [08 — Migration](../../updates/backlog/08-migration-phased-cutover-plan.md).
- Soft-delete means every list, view, digest and statistic filters deleted rows
  by default. That filter is easy to forget in a new query; make it the default
  at the data-access layer rather than at each call site.
