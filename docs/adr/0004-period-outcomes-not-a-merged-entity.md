# LVTM-0004 — Habit and Allowance stay separate; the streak mechanism is shared

**Status:** Accepted (2026-08-17)
**Source:** [10 — Limits & allowances](../../updates/shipped/10-limits-and-allowances.md) D2

## Context

[01 — Domain model](../../updates/shipped/01-domain-model-task-goal-habit.md)
defined **Habit**: a recurring commitment, binary per date, with a streak,
a permanent best, earned shields (10/25/50/100, hold max 2) and an explicit
pause.

Ticket 10 then needed **Allowance**: a quantity tracked against a per-period
bound — a calorie Cap, a frivolous-spend Cap, a protein Floor — with a live
`Remaining` gauge. It wants the same streak, the same best, the same
shields, the same pause.

That overlap made unification tempting, and ticket 10 charted it as the
load-bearing fork: one entity carrying `direction: at_least | at_most` and
`measure: binary | quantity` would write the streak machinery exactly once,
and would additionally cover `binary × at_most` — the abstinence habit
("no alcohol") that neither entity obviously owned.

## Decision

**Two entities, one shared mechanism.**

`Habit` keeps precisely the shape ticket 01 gave it. `Allowance` is a
separate, quantity-valued entity with its own Entry log, unit and
direction. Ticket 01 is **not** amended.

The reuse is achieved one level down. Both entities settle each closed
period into a single shared vocabulary:

```
period outcome = met | failed | shielded | paused
```

Each entity decides only what *produces* each outcome:

| | `met` | `failed` |
|---|---|---|
| **Habit** | a Completion exists for the period | none exists at close |
| **Allowance** | period closed within bound | Cap crossed, or Floor unmet, at close |

Streak, Best, Shield earning and Shield spending are then defined over the
outcome sequence **alone**, with no knowledge of what produced it. Written
once, as unification promised — without the entities merging.

Two supporting findings made this affordable:

1. **Abstinence needs no special cell.** `binary × at_most` was the most
   attractive square of the 2×2, and a quantity-valued entity already
   expresses it as `Cap 0`, where any Entry breaches. The unification's
   best argument evaporates on inspection.
2. **The lifecycles genuinely differ.** A Completion is at-most-one-per-date
   binary domain truth, known the moment you log it. An Entry is
   many-per-period, carries a unit and a magnitude, and leaves its period
   *indeterminate* until close, because the next Entry can still blow it.
   That is a different lifecycle, not a different flag on one shape.

## Consequences

**Gained.** Each entity's meaning stays sharp, and each surface serves one
motivation — a Habit says "go do it", an Allowance says "don't", and no
component has to render both from the same props. Ticket 01's decisions
stay closed rather than being reopened months later. Adding a third
streaking thing later costs only a mapping into the outcome vocabulary.

**Cost, accepted.** A fifth entity to model, migrate and render. Two
shield pools to earn and display rather than one — deliberately separate,
so a blown calorie day can never burn the cushion around a gym streak,
extending the same firewall
[09 — Progression](../../updates/backlog/09-progression-xp-levels.md) already
required for overdue Goals. And the outcome enum becomes a real coupling
point: a fifth outcome value would touch both entities at once.

**Rejected: the merged `Commitment` entity.** Rejected on the two findings
above plus the interface cost — one editor, one detail page and one widget
would each carry a `measure` branch through every layer, in a codebase whose
stated convention is small focused files and no premature abstraction.

## Relationship to LVTM-0001

This is [LVTM-0001](./0001-derive-dont-store-counters.md) — *derive, don't
store* — applied to a second entity, and the outcome sequence is the seam
that makes it cheap. An Allowance stores Entries and a bound, nothing else:
`Remaining`, `Pace`, every period outcome, the streak and the shield balance
are all folds over that log.

The no-rollover decision (ticket 10 D6) exists to protect exactly this
property. With rollover, one period's bound would depend on the previous
period's leftover, so a single backdated Entry would silently rewrite every
later verdict in a cascade. Without it, periods are independent and a
backdated Entry can only change the period it lands in.
