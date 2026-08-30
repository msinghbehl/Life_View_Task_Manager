# 02 — Categorization / life-domain taxonomy

Status: shipped
Type: wayfinder:grilling
Assignee: msinghbehl

## Question

What's the categorization scheme going forward?

Specifically:
- Do the life-domain views (Fitness, Financial, Professional,
  Personal/Daily) become a first-class "Domain" field distinct from
  Task_IQ's existing `Category` enum (Work, Side Projects, Personal,
  Health, Finance, Learning, Errands, Other), or does the domain
  taxonomy replace/absorb it?
- Can one item belong to more than one domain (e.g. "negotiate a raise"
  is both Professional and Financial), or is it strictly one-to-one?
- Is the domain list fixed at four (Fitness, Financial, Professional,
  Daily) or user-extensible later?

Interacts with [01-domain-model-task-goal-habit](../shipped/01-domain-model-task-goal-habit.md) ✅
(not strictly blocked by it, but the two should stay consistent) — the
Web UI & Views ticket and UI Mockups ticket are blocked on this one.

## Comments

### Resolution — 2026-08-16

Grilled to a decision. The three headline answers: the domain taxonomy
**replaces** `Category` (one axis, renamed **Area**); membership is
**strictly one** with cross-area visibility earned through Goal links;
and the list is **user-extensible from v1**, not fixed.

Two reframings did most of the work, and both changed what the question
even was:

**A view is a saved question; an Area is stored data.** They are not the
same thing and don't need the same cardinality. Wanting many views does
not require many tags — a Professional view can ask for `Work` *and*
`Career` without "Professional" ever being written on a row. Once these
came apart, the "one field or two" question collapsed: a second, coarser
field would be predictable from the first, and a field you can compute is
a field you shouldn't store.

**Daily is not an area.** Of the four views in the original question,
three are life areas and one is a *time slice* — today's work plus
long-standing Open Loops, drawn from every area. Nothing is ever tagged
`Daily`. Views therefore come in two flavours: **area views** and **time
views** (Daily, dashboard). This is why `Daily` is absent from the list
below and why the count went from four to six.

---

#### D1 — One Area per thing, not two

Each Item/Goal/Habit/Limit carries exactly one **Area**. Rejected a
two-field scheme (fine `Category` + coarse `Domain`): for nearly every
value the coarse field is derivable from the fine one, so it would carry
no information while adding a decision to every capture and a second enum
to keep in sync. Rejected free-form tags outright — the fixed-vocabulary
discipline that held in Task_IQ still holds (see D5 for how that squares
with extensibility).

#### D2 — Work and Career are separate Areas

**Work** is current-job obligation: externally set, always loud.
**Career** is self-directed trajectory: learning, side projects,
networking, applications, portfolio.

The split is load-bearing rather than cosmetic. Career work is the first
thing crushed by a busy work week, and merging the two means it gets
crushed *invisibly* — buried in the same list. Its own Area gives it its
own surface, which is the only way the loss becomes noticeable. Task_IQ
already half-encoded this by keeping `Work`, `Side Projects` and
`Learning` as distinct values.

#### D3 — Six Areas plus `Unsorted`

| Area | Covers |
|------|--------|
| `Fitness` | body: training, food, sleep, medical |
| `Financial` | money: bills, saving, investing, spend |
| `Work` | current job |
| `Career` | learning, side projects, networking, applications |
| `Personal` | chores, admin, errands, relationships |
| `Leisure` | entertainment, screen time, hobbies |
| `Unsorted` | the classifier could not tell — a triage state, not an area |

`Errands` folds into `Personal`; `Learning` folds into `Career`.
`Leisure` is genuinely new, forced by
[10 — Limits & allowances](./10-limits-and-allowances.md): the
screen-time limit needs somewhere to live and none of the original four
was it.

`Unsorted` replaces Task_IQ's `Other`. The rename is not decorative —
`Other` names a *category of thing*, which invites items to legitimately
belong there forever. `Unsorted` names a *state of not having decided*,
which is self-evidently temporary. See D7 for the mechanism that keeps it
that way.

#### D4 — Cross-area items surface through their Goal link

The motivating case — "negotiate a raise" is `Work`-shaped effort serving
a `Financial` outcome — is answered without a second field. Ticket 01
already established that Tasks and Habits link many-to-many to Goals, and
D7 gives Goals an Area of their own.

So an area view resolves to:

- items tagged with that Area — the main list, and
- items linked to a **Goal** tagged with that Area — shown separately as
  a *contributing* group.

This is more truthful than a second tag: the Area says what *kind of
work* something is, the Goal link says what *outcome* it serves, and
those are genuinely different facts. It also means cross-area membership
has to be **earned by a real link** rather than merely asserted, so the
Financial view can't fill up with things someone once felt were
finance-adjacent.

Rejected an optional secondary tag: it reintroduces the two-field shape
of D1 on a per-item basis, and optional fields get filled inconsistently
— which makes the view that depends on them unreliable, which is worse
than not having it.

#### D5 — Areas and views are both user-extensible in v1

You can add Areas and build your own views from launch. This was chosen
over the recommended "fixed tags, query-shaped views" option, and it has
three consequences that are now part of the spec.

**Areas become seed data, not a code enum.** The six above ship as seeded
rows. The workspace convention "never write an off-list value to storage"
is *retained* — validation now runs against the live Area list rather
than a compile-time constant. Recorded as
[LVTM-0003](../../docs/adr/0003-areas-are-extensible-seed-data.md).

**An Area is a record, not a string:**

```
Area {
  id           stable, never reused, never changes   (per LVTM-0002)
  label        display name; freely editable
  description  what belongs here — read by the classifier (see D8)
  seeded       whether it shipped by default
}
```

The stable id is what makes rename free: relabelling `Fitness` → `Health`
touches one row, not four hundred, and breaks no view.

**Three lifecycle operations, not one.** The "add" button is the easy
part; extensible taxonomies fail on the other two:

- **Add** — optionally followed by a bulk re-tag sweep over existing
  items, because a new Area does not retroactively claim the rows that
  should have been it. Without the sweep, a freshly added Area looks
  broken (empty and wrong) rather than new.
- **Rename** — label only, per above. Free.
- **Merge / retire** — every item using the Area must be reassigned
  first. Rows are never orphaned and an Area id is never reused, which
  keeps historical Ledger stamps (D10) resolvable forever.

#### D6 — Two classes of view

- **Bespoke** — the six seeded Areas each get a hand-designed page with
  Area-specific widgets (Fitness shows a calorie gauge and workout
  streaks; Financial shows spend against limits). These are designed, not
  generated.
- **Generic** — any view you build yourself gets the standard layout:
  filtered list of Tasks/Goals/Habits/Limits plus the widgets that work
  for any Area (streaks, goal progress, completion heatmap).

Rejected making *every* view generic-and-composable, including the six:
it's more to build up front, and it makes the six surfaces used daily
only as good as one's own widget assembly. Rich where it's earned,
useful everywhere else.

This decision is the direct cause of the ticket split recorded below —
"a proper session for each of the bespoke ones" was an explicit ask.

#### D7 — Every Item, Goal, Habit and Limit carries exactly one Area, required

All four top-level entities, always. **Completions** and **Ledger**
entries do *not* carry their own Area — they are events beneath something
already tagged and inherit it (with one exception: see D10).

Goals being required is what makes D4 work at all; an untagged Goal would
appear in no area view and would silently confer no cross-area visibility
on anything linked to it.

**`Unsorted` is machine-only.** It is a legal outcome of bot capture and
never offered in the web UI, so anything created or edited by hand is
forced to choose a real Area. This is the whole mechanism keeping the
triage queue drainable: `Other` in Task_IQ grows without bound precisely
because it is freely choosable. The dashboard surfaces the Unsorted count
so the failure is visible rather than silent.

#### D8 — The classifier may abstain

`Unsorted` is offered to the model as an explicit legal answer with the
instruction not to guess, and off-list responses fall back to it as a
safety net. No confidence scores and no threshold — self-reported LLM
confidence is not well calibrated, and a threshold is one more knob that
is always slightly wrong.

Because of D5, **the classifier prompt is built from the live Area list at
runtime**, injecting each Area's `label` and `description`. This is what
lets an Area you invented yesterday receive items today, and it is the
reason `description` is a required field on the Area record rather than a
nicety.

Re-tagging is **web UI only**. The bot captures; it does not curate.

#### D9 — Migration maps seven values by table, re-classifies only `Other`

| Task_IQ `Category` | → | Area |
|---|---|---|
| `Work` | → | `Work` |
| `Side Projects` | → | `Career` |
| `Learning` | → | `Career` |
| `Health` | → | `Fitness` |
| `Finance` | → | `Financial` |
| `Errands` | → | `Personal` |
| `Personal` | → | `Personal` |
| `Other` | → | *re-classified* → real Area, or `Unsorted` |

Seven values are unambiguous and cost nothing to map. `Other` is the only
pile where the information is genuinely missing — it is exactly where the
old classifier already failed — so it is the only pile worth spending API
calls on. Anything the new classifier still can't place lands in
`Unsorted` for manual triage.

Rejected re-classifying everything: one API call per row, and it
re-decides rows that were already correct, nondeterministically, with no
stable before/after to diff. Rejected mapping `Other` → `Unsorted`
wholesale: if that pile is large, the triage queue is unusable on day one
and D7's drainable-queue property dies on arrival.

**Nothing maps to `Leisure`.** It fills by hand. Expected, not a defect.

⚠️ Execution belongs to
[08 — Migration & phased cutover](../shipped/08-migration-phased-cutover-plan.md),
which owns the row counts and the script. This ticket owns only the
mapping. The `Other` pile's size is unknown until the live Sheet is read.

#### D10 — Every Ledger entry stamps its Area at award time

```
LedgerEntry { when, source, delta, area }
```

The Ledger is append-only history, so an Area not recorded at write time
is gone permanently — it cannot be derived later, because the parent's
Area may have been changed or merged since. Same principle as ticket 01's
"delta priced at the moment it was awarded": the entry records what was
true then.

This is the one place an Area is duplicated rather than inherited, and
that is deliberate.

Costs one column. Leaves per-Area XP breakdowns, per-Area levels, and
"where did my effort actually go this month" *available* to
[09 — Progression](./09-progression-xp-levels.md) without
committing to any of them — 09's decision that XP is global and
single-number stands untouched.

#### D11 — The field is named `Area`

Not `Category`, and not `Domain`.

Against `Category`: Task_IQ's Sheet keeps a live column of that exact
name, holding a *different* eight-value list, for the entire phased
cutover. Sharing the name makes "what's the category?" ambiguous in code,
in review, and — worst — in the migration script that has to read both.
`Category → Area` is a mapping line that cannot be misread.

Against `Domain`: already means something else in this repo
(`docs/agents/domain.md`, `/domain-modeling`, "the domain model").

---

### Follow-on: ticket 05 split into three

D6 gave the Web UI ticket six bespoke pages plus a dashboard plus a
heatmap — more than one session can hold without going shallow on exactly
the views that matter most. Split, at the user's direction:

- **[05 — View grammar & widget kit](../shipped/05-view-grammar-and-widget-kit.md)**
  — what a view *is*, the generic layout, navigation, the shared widget
  set. Blocks the other two.
- **[11 — The six Area views](./11-area-views-spec.md)** — the
  bespoke pages.
- **[12 — Dashboard & calendar heatmap](../shipped/12-dashboard-and-heatmap.md)**
  — the convergence surface.

### Downstream effects on other tickets

- **[03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)**
  — schema gains an `areas` table (D5's record shape), an `area_id` on
  four entities (D7), and an `area_id` column on the Ledger (D10).
- **[04 — Telegram bot evolution](./04-telegram-bot-evolution.md)**
  — classifier prompt is runtime-built from the live Area list, must
  offer abstention, and the bot does not re-tag (D8).
- **[08 — Migration](../shipped/08-migration-phased-cutover-plan.md)** —
  D9's mapping table is an input; needs the `Other` row count.
- **[09 — Progression](./09-progression-xp-levels.md)** — may now
  consider per-Area breakdowns; global-single-number is unchanged.
- **[10 — Limits & allowances](./10-limits-and-allowances.md)** —
  a Limit carries a required Area (D7); `Leisure` exists for the
  screen-time case.


---

## ⚠️ Settled since — [16 — Backdating restores the streak but not the XP](./16-backdating-cannot-restore-xp.md)

**D10 is superseded.** *"Every Ledger entry stamps its Area at award time"* —
there is no Ledger. [LVTM-0026](../../docs/adr/0026-the-economy-is-a-fold-not-a-ledger.md)
deleted the table, and **Area is now inherited live** from the source entity at
fold time.

The deciding argument was D10's own reasoning turned against it. D10 said the
Area *"cannot be derived later, because the parent's Area may have been changed
or merged since"* — but **D5 permits merges**, so a stamped row can point at an
Area that no longer exists. `Growth`'s breakdown then either renders a slice for
a deleted Area or drops it and stops summing to 100%, and 11 built `AreaShare`
with the rival **computed rather than named** precisely *"so it survives 02 D5's
renames and merges."* The stamped id was the one thing on that screen that did
not.

⚠️ **Consequence for D8 and for 05's sweep**: re-filing an Area now re-files its
XP history — which
[LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)
says is correct (*"re-filing re-files history, which is what filing means"*),
and which makes a re-filing a **Correction** under
[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md).

**D11 is unaffected** — the `Category` → `Area` rename stands on its own
grounds.
