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
cutover — see `updates/MAP.md`.

**Read `docs/adr/README.md` first, not the Task_IQ repo.** That index carries
every inherited Task_IQ decision with its status here (carried forward /
superseded / reopened / still live), so you do not need to leave this repo to
know where a constraint stands. Task_IQ's contributed vocabulary is already
inlined in this repo's `CONTEXT.md`.

Only [08 — Migration](../../updates/backlog/08-migration-phased-cutover-plan.md)
genuinely needs to read `../Task_IQ` — it needs the live Sheet's shape and the
bot's current code. Everything else that mentions Task_IQ is provenance.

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
