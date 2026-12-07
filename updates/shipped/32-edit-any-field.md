# 32 — Spec: edit any field on any entity

Status: ready-for-agent

Supersedes the backlog note of the same number.

**Phase A (this spec): `core` + HTTP.** Phase B is the web UI, which gets
its own ticket once the routes exist and their refusals are known-good. A
half-built edit form over an unsettled contract is the worse order.

## The field taxonomy — decided, not open

Every editable thing falls in exactly one of four buckets. ⚠️ Three of
these look plain and are not; getting one wrong silently corrupts history.

**1. Versioned** — read by `mark(day) = satisfied ÷ required`
([LVTM-0024](../../docs/adr/0024-anything-the-closed-period-fold-reads-is-versioned.md)).
Edited by Supersede (from the next boundary) or Correct (in place).

| Field | Routes today |
|---|---|
| `allowance.bound` | ✅ exist (`api_routes/versions.py`) |
| `habit.schedule` | ✅ exist |
| `item.due_date` | ❌ **the gap this phase closes** — `task_due_date_version` (migration 0017) has no HTTP surface |

**2. Refused** — changes what a *period is*, so no continuity exists to
version. Archive and recreate. ⚠️ These must be **visibly refused with the
reason**, never silently absent: a refused edit is a decision, and a
missing field reads as an oversight.

`allowance.direction` · `allowance.period` · `allowance.unit` ·
`habit.schedule_kind` · `goal.measure_kind` · `goal.unit`

**3. Special-cased** — mutable, but only through an existing act that
charges a price. ⚠️ A plain `PATCH` on any of these **bypasses a
punishment** and must be refused, pointing at the real verb.

| Field | Must go through | Why a PATCH is wrong |
|---|---|---|
| `goal.target_date` | `core.goals.extend_goal` | Extend costs a written reason and increments the permanent `slip_count`, capped at 3. A PATCH is a free, unlimited extension — it deletes the whole punishment |
| `goal.kind` | `convert_to_dated` | Open-ended → Dated is one legal transition, not a free-text field |
| `goal.achieved_at` / `missed_at` | `mark_achieved` / `mark_missed` | Event records, not settings |
| `item.status` | `complete_task` / `delete_item` | ditto |
| `allowance.archived_from` | the archive path | ditto |

**4. Plain** — LVTM-0024 excludes these deliberately; re-filing an Area
*should* re-file its history.

`name` (habit/allowance/goal) · `item.body` · `area_id` (all four) ·
`goal.start_value` · `goal.target_value` · `goal.review_cadence_days` ·
`motivation.body` / `motivation.caption`

## D1 — One route shape

`PATCH /entities/{kind}/{id}` where `kind` ∈ `habit|allowance|goal|task`.
Body carries only the fields being changed. Bucket 4 applies; buckets 2
and 3 return **400 with the reason and the alternative**, e.g.

```
{"detail": "period is permanent — a Cap's period defines what a period
 IS, so there is no continuity to version. Archive this Allowance and
 create a new one."}
```

⚠️ Every refusal message must name *what to do instead*. "Not editable"
alone is the failure this ticket exists to fix.

## D2 — `core/` owns every write

`api_routes/motivation.py` currently writes `body`/`caption` with inline
SQL because `core.motivation` has no edit primitive. Add one and route
through it. No new inline SQL in any route.

## D3 — Task due-date editing reuses the versioned machinery

`core/task_due_dates.py` already has `establish_or_supersede_due_date`
(Supersede, next-day boundary) and `correct_due_date` (in place). Expose
both, matching `api_routes/versions.py`'s existing shape rather than
inventing a second idiom. ⚠️ They stay **two distinct routes** — never
inferred from the size of the change
([LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)).

## D4 — Validation happens in `core`, not the route

The bot will eventually reach the same edits. Any rule enforced only in
`api_routes/` is a rule the bot can bypass — the exact shape of the
negative-Entry-amount hole found in the stabilization pass.

## Validation gate

- [ ] Renaming and re-filing (`area_id`) works for all four kinds.
- [ ] `goal.target_value` / `start_value` / `review_cadence_days` edit.
- [ ] Every bucket-2 field returns 400 naming archive-and-recreate.
- [ ] `goal.target_date` PATCH returns 400 pointing at Extend — with a
      test proving `slip_count` cannot be bypassed.
- [ ] Task due-date Supersede lands next-day; Correct edits in place;
      both are separate routes.
- [ ] Motivation body/caption edits go through `core.motivation`, and no
      route file contains an `UPDATE` statement.
- [ ] Re-filing an Area moves that entity's historical XP (LVTM-0024's
      deliberate exclusion) — assert it, don't assume it.
- [ ] Full suite green; `ruff` clean; no file over ~300 lines.

---

## Shipped — 2026-09-06 (`e4b378f`)

Status: **shipped**. Every gate line above is met; validated adversarially
over three rounds (implement → validate → fix → re-validate), with each
fix proven by *mutation* rather than by assertion.

### What review caught that the tests did not

**A second write path silently invalidated a documented invariant.**
`core.goal_readings.progress` divides by `(target_value - start_value)`
and carried a comment reasoning *"create_goal already refuses
start_value == target_value, so this denominator is never zero."* That
was true when written. `edit_goal` — added by this ticket — became a
second write path to those columns and never asked
`_validate_measure_fields`, so a single PATCH setting the two equal made
`progress` raise `ZeroDivisionError` on every subsequent read. Neither
`api_routes/widgets/goals.py` nor `api_routes/goal_absorption.py` catches
it, so the Growth view, the Area page and that Goal's block would 500
permanently, unrecoverable through the UI. Reproduced through `core`
directly, so the bot would have walked straight through it.

⚠️ The guard now lives in `core.goals_edit._validate_measure_edit`, and
`progress`'s comment names **both** write paths plus the obligation on
any third. *A comment that reasons from another function's behaviour is a
tripwire, not documentation — adding a write path silently disarms it.*

**A kind-keyed blacklist let foreign fields through as false successes.**
The refusal maps were keyed by kind, so a field belonging to a *different*
kind matched no bucket, fell through every check, and reached an
`_edit_*` helper that reads only its own keys and drops the rest —
`PATCH /entities/habit/{id} {"target_date": ...}` answered
`200 {"ok": true}` having written nothing. Replaced with a per-kind
whitelist (`_PLAIN_FIELDS`). ⚠️ **A false success is worse than either
alternative**: a refusal teaches, a missing field reads as an oversight,
but `{"ok": true}` actively asserts a write that never happened.

A related trap: `bound` was declared `str | None`, so the natural
`{"bound": 999999}` died as a Pydantic *type* error before the refusal
could speak. Refused fields are now typed `Any` — the refusal is the
entire reason they are declared.

### Two tests were rewritten because they encoded the bug

`test_edits_goal_start_value` / `test_edits_goal_target_value` created an
*unmeasured* Goal and set one measure field alone, leaving
`start_value=100, target_value=NULL`. They passed only because the guard
was missing. ⚠️ Flagged explicitly to the validator as a
"test-changed-to-fit-implementation" suspect and cleared on the merits.

### Deferred, deliberately

**Phase B — the web UI for editing.** The routes and their refusals are
now known-good, which was the precondition. `PATCH` is currently reachable
only by hand.
