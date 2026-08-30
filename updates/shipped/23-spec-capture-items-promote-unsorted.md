# 23 — Spec: Capture — Items, Promote & the drain queues

Status: ready-for-agent
Type: spec
Phase: 2 of 10

Blocked by: [22 — Foundation](./22-spec-foundation-schema-units-periods.md)

Vocabulary: [CONTEXT.md](../../CONTEXT.md) → *Captured things*.
Governing ADRs: [LVTM-0002](../../docs/adr/0002-stable-ids-and-soft-delete.md),
[LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md).

## Problem Statement

Task_IQ's capture surface works and is the one thing about the predecessor
worth keeping: text the bot, and a thought becomes a row. What it lacks is
anywhere for a captured thought to *go* — an **Idea** that becomes a
commitment has to be retyped, and a long-standing to-do is indistinguishable
from a task you wrote this morning.

Two failure modes have to be designed out rather than inherited:

- **Task_IQ's `Other` became a junk drawer.** Anything the classifier could
  not place landed there and stayed. A category that accumulates is not a
  category, it is a leak.
- **A captured thought that is promoted must not be destroyed.** If turning an
  Idea into a Goal rewrites the Idea, the record of having had the thought —
  and when — is gone.

## Solution

Build the **Item** half of the domain: the three capture types, the **Area**
requirement, soft-delete, **Promote** that preserves its source, the derived
**Open Loop** view, and the two queues — **Unsorted** and (in phase 8)
**Unclassified** — that are designed to *drain* rather than accumulate.

This is the phase after which the system can do everything Task_IQ does,
minus notifications.

## User Stories

1. As the single user, I want to capture a thought in one message, so that
   friction never stops me recording it.
2. As the single user, I want every captured thing to be exactly one of a
   **Task**, an **Idea** or a **Note**, so that "will do / might do / just
   know" stays a real distinction rather than a mood.
3. As the single user, I want a **Task** I intend to complete, so that it can
   be marked Done.
4. As the single user, I want an **Idea** I have not committed to, so that
   capturing it costs me no obligation.
5. As the single user, I want a **Note** that is never "done", so that
   reference facts do not sit in my task list looking incomplete.
6. As the single user, I want every Item to carry exactly one **Area**, so
   that everything is reachable from some page.
7. As the single user, I want to see my dateless open Tasks oldest-first, so
   that genuinely long-standing to-dos surface themselves without my
   maintaining a "someday" list.
8. As the single user, I want an **Open Loop** to be a question rather than a
   status I have to set, so that nothing rots because I forgot to re-file it.
9. As the single user, I want to promote an Idea into a Task, so that
   committing to it is one action.
10. As the single user, I want to promote an Idea into a **Goal** or a
    **Habit**, so that a thought can become a commitment without retyping.
11. As the single user, I want to promote a Task into a Habit, so that
    noticing "I keep re-adding this" turns into a routine.
12. As the single user, I want the promoted source Item kept and linked, so
    that I can still see when the thought first arrived.
13. As the single user, I want promotion to happen on a form rather than in
    chat, so that a Goal gets the target date and a Habit gets the schedule
    that each genuinely needs.
14. As the single user, I want deleting to be a soft-delete, so that nothing I
    wrote is ever actually gone.
15. As the single user, I want a Task to move `Open → Done` and nothing else,
    so that its lifecycle is small enough to reason about.
16. As the single user, I want things the classifier could not place to sit in
    **Unsorted**, so that a bad guess never buries a real item under a wrong
    Area.
17. As the single user, I want **Unsorted** to be offered nowhere in the UI,
    so that it cannot become a resting place I select on purpose.
18. As the single user, I want an **Unsorted** count visible on **Today**, so
    that the queue is drained by being visible rather than by discipline.
19. As the single user, I want to correct one Item's Area from chat, so that a
    wrong guess is fixed where I noticed it.
20. As the single user, I want bulk re-tagging to stay on the web, so that I
    scan a list before overwriting anything.
21. As the single user, I want a bare number to mean an Item everywhere, so
    that `done 4` means the same thing in both bots during cutover.

## Implementation Decisions

### The Item

- **Every Item is exactly one of `Task`, `Idea`, `Note`.** Carried forward
  from Task_IQ unchanged. The load-bearing split is *Task = will do, Idea =
  might do, Note = just know*.
- **Exactly one Area, required**, on every Item — enforced against the live
  Area list from phase 1.
- **Status:** a Task moves `Open → Done`. Any Item may become `Promoted`
  (keeping a link to what it became) or `Deleted` (soft-delete; the row
  stays).
- A **Note** is never "done" — the UI must not offer the action.

### Open Loop

- **An Open Loop is a derived view over dateless Open Tasks, sorted
  oldest-first.** It is ⚠️ **not a stored type, status or flag** — there is
  nothing to set and nothing to migrate.
- Phase 6 renders it as a single `FilteredList` widget. It needs no code of
  its own; this phase only guarantees the query is expressible.

### Promote

- Four transitions: `Idea → Task`, `Idea → Goal`, `Idea → Habit`,
  `Task → Habit`.
- ⚠️ **The source Item is never rewritten or deleted.** It takes status
  `Promoted` and keeps a link to what it became.
- **Capture stays fast in Telegram; the web UI supplies what the new entity
  needs** — a Goal's target date, a Habit's schedule. Phase 8 fixes the
  mechanism: the bot replies with a *link*, creates nothing, and the source
  Item flips to `Promoted` only when the form is submitted.
- The Goal and Habit *targets* of a promotion are built in phases 3 and 4.
  This phase builds the transition and the link; a promotion to a not-yet-built
  target is out of scope until then.

### Unsorted

- The classifier is told **it may abstain rather than guess** (phase 8).
  What it abstains on lands in **Unsorted**.
- **Machine-reachable only.** The web UI never offers it; anything created or
  edited by hand must choose a real Area. Enforced in phase 1's validation and
  re-asserted at every write path here.
- Surfaced as a **count on Today's inbox row** (phase 7), which is what makes
  it a queue that drains.
- ⚠️ Read the failure it exists to prevent: Task_IQ's `Other` grew because
  nothing made its size visible and it was selectable by hand. Both causes are
  removed, not one.

### Area correction is capture; bulk curation is web

LVTM-0009 narrowed an earlier blanket rule. Correcting **one thing's** Area is
*capture* and stays available in chat — the bot puts the proposed Area on
screen before the write, so correcting it is structurally unavoidable. **Bulk
sweeps, Area merges and draining `Unsorted` are *curation* and stay web-only**,
because curating means scanning first and Telegram is a poor list surface.

### Id prefix

- **A bare number is an Item.** `G`, `H`, `A`, `E` prefix Goal, Habit,
  Allowance and Entry.
- Purely a reference convention over per-table ids — storage is unchanged.
  Items keep the bare form because they are by far the most-referenced, and
  because it lets `done 4` mean the same thing in both bots during cutover.

## Testing Decisions

**What makes a good test here:** it asserts the observable lifecycle — what
status a row holds, what a query returns, what a promotion left behind — never
how the transition was implemented.

Tested at the **`core/` seam** (this phase has no HTTP surface yet; phase 6
adds API-level coverage of the same behaviour).

- **Item lifecycle** — every legal transition, and that illegal ones are
  refused: a Note cannot be Done; a Deleted Item stays readable; a Promoted
  Item keeps its link.
- ⚠️ **Promote preserves its source** — after every one of the four
  transitions, assert the original Item still exists, is readable, holds
  status `Promoted`, and links to what it became. This is the single most
  important test in the phase.
- **Open Loop** — assert it is a *query*: a Task with a due date drops out
  when the date is set and returns when cleared, with no write to the Task
  beyond the date itself. Assert oldest-first ordering.
- **Unsorted** — a hand-supplied `Unsorted` Area is rejected at every write
  path; a machine-supplied one is accepted; the count query is correct.
- **Areas** — an Item cannot be written with no Area, or with an Area outside
  the live list.
- **Id prefix** — a bare number resolves to an Item; a prefixed reference
  resolves to its own table; an unknown prefix is refused rather than guessed.

**Prior art:** phase 1's period and unit test layout. Follow its
table-driven style.

## Validation gate

Phase 3 does not start until all hold:

- [ ] All four **Promote** transitions preserve and link their source.
- [ ] **Open Loop** is derived — no column, no status, no backfill.
- [ ] `Unsorted` is unwritable by hand at every path and its count is correct.
- [ ] No Item can exist without exactly one live Area.
- [ ] Soft-delete leaves every row readable; nothing is hard-deleted.

## Out of Scope

- **Goals and Habits themselves** — phases 3 and 4. This phase builds the
  promotion *transition*, not its targets.
- **The classifier** — phase 8. Here, the Area arrives as an argument.
- **`Unclassified`** — it is a *capture* state belonging to phase 8, and is
  deliberately **not** an Item: it is not yet known *what* it is, so filing it
  as a Note would assert something untrue.
- **The `/inbox` screen** — phase 7.
- **The Sweep** — phase 7. Its rule (bulk curation is web-only) is fixed
  here; its surface is not.

## Further Notes

**Unsorted and Unclassified are siblings and worth reading together:**
*Unsorted* means we know what it is but not where it goes; *Unclassified*
means we do not yet know what it is. Both are machine-reachable only, both are
surfaced on Today's inbox row, and both must **drain**. This phase builds the
first; phase 8 builds the second against the same rules.

The **Open Loop** decision is the quiet one worth defending. Making it a
derived view rather than a status is what stops the system needing a
maintenance ritual — there is no "review your someday list" chore, because the
list computes itself from data you were already recording.
