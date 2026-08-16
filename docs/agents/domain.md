# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`CONTEXT.md`** at the repo root — the domain glossary and vocabulary, once it exists.
- **`docs/adr/`** — read ADRs that touch the area you're about to work in, once any exist.

If any of these files don't exist yet, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. The producer skill (`/grill-with-docs`) creates them lazily when terms or decisions actually get resolved.

## Predecessor project

This project is the successor to **Task_IQ** (sibling repo, local path
`../Task_IQ`), a Telegram capture bot that stored everything in a Google
Sheet. Life View Task Manager is migrating off that datastore in a phased
cutover — see `updates/MAP.md`. When a decision touches migration, the
capture surface, or anything Task_IQ already solved, read Task_IQ's
`CONTEXT.md` and `docs/adr/` for the prior domain language and load-bearing
decisions (e.g. stable non-reused IDs, soft-delete only) before deciding
whether to carry the constraint forward or explicitly supersede it.

## File structure

Single-context repo, same shape as Task_IQ once populated:

```
/
├── CONTEXT.md
├── docs/adr/
└── updates/
    ├── MAP.md
    ├── PRD.md
    ├── backlog/
    ├── in-progress/
    └── shipped/
```

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `CONTEXT.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal — either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/grill-with-docs`).

## Flag ADR conflicts

If your output contradicts an existing ADR (this repo's own, or a Task_IQ ADR you're deciding whether to carry forward), surface it explicitly rather than silently overriding:

> _Contradicts ADR-0004 (soft delete only) — but worth reopening because…_
