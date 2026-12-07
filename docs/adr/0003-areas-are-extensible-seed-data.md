# LVTM-0003 — Areas are extensible seed data, not a code enum

**Status:** Accepted (2026-08-16)
**Source:** [02 — Categorization](../../updates/shipped/02-categorization-life-domain-taxonomy.md) D5

## Context

Every Item, Goal, Habit and Allowance carries exactly one **Area** — the
life area it belongs to (D1, D7). (02 wrote "Limit"; ticket 10 renamed that
entity to **Allowance**.)

Task_IQ modelled the equivalent field as a tuple constant in `config.py`
(`VALID_CATEGORIES`, eight values) which the classifier was required to
choose from, with an off-list fallback. The workspace convention states
the rule generally: *enforce fixed enums at classification/validation
boundaries — never write an off-list value to storage.* It held in
Task_IQ and prevented the classic LLM-classifier failure of near-duplicate
vocabulary (`Fitness` / `fitness` / `Gym`) silently fragmenting every
query.

This project wants Areas the user can add, rename and retire without a
code change.

## Decision

The Area list is **data**, not a constant. The six defaults ship as seeded
rows and are editable like any other.

The fixed-enum rule is **retained, not dropped** — its enforcement point
moves. Validation runs against the *live* Area list rather than a
compile-time constant; an off-list Area id is still never written to
storage. The guarantee is unchanged: every stored Area value resolves to a
real Area. What changed is that the list is now queried instead of
imported.

An Area is a record, not a string:

```
Area {
  id           stable, never reused, never changes
  label        display name; freely editable
  description  what belongs here — injected into the classifier prompt
  seeded       whether it shipped by default
}
```

Three consequences are binding:

1. **The classifier prompt is built at runtime** from the live list,
   injecting each Area's `label` and `description`. `description` is
   therefore required, not decorative — it is the only thing that lets a
   newly invented Area receive items.
2. **Stable ids carry the reference; labels are display-only.** Renaming
   an Area touches one row and breaks no view. This is
   [LVTM-0002](./0002-stable-ids-and-soft-delete.md) applied to a second
   kind of entity.
3. **Retiring an Area requires reassigning everything using it first.**
   Rows are never orphaned, and an id is never reused — which is what
   keeps historical Ledger stamps resolvable forever.

## Consequences

**Gained.** The taxonomy can follow the user's life without a deploy. This
matters more than usual here: the value of an Area is that it earns a
view, and the six defaults are one person's guess at their own life in
2026.

**Cost.** Three things get harder, and all three are accepted knowingly:

- The classifier can no longer be tested against a hardcoded list. Tests
  must seed Areas and assert against what was seeded.
- Adding an Area does not retroactively claim the rows that should have
  been it, so a fresh Area looks *broken* rather than *new*. Mitigated by
  the optional bulk re-tag sweep on add (D5) — the sweep is part of the
  feature, not a follow-up.
- Every read path that resolves an Area label now involves a lookup where
  a constant used to suffice.

**Rejected: free-form string tags.** Removing the vocabulary constraint
entirely would have been simpler still, and is precisely the failure the
original convention existed to prevent. Extensible ≠ unconstrained: you
may mint a new Area deliberately, but never by typo.

## Relationship to the inherited convention

This does not supersede the workspace's fixed-enum rule; it narrows its
scope. The other enums in play — Item type (`Task`/`Idea`/`Note`), status
values, Goal kind, Habit schedule kind — remain compile-time constants,
because each is load-bearing on *behaviour*: adding a fourth Item type
means writing code. Area is the only one of them that is purely a
label on an axis, which is exactly why it is the only one that can safely
become data.
