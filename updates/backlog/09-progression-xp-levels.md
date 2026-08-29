# 09 — Progression system: XP, levels & penalties

Status: ready-for-human
Type: wayfinder:grilling

## Question

How is the XP / levelling economy tuned?

[01 — Domain model](../shipped/01-domain-model-task-goal-habit.md) fixed the
*shape* of this subsystem and deliberately left the *economy* open. Already
decided, and not up for renegotiation here:

- It exists, it is **global and single-number** (one XP total, one level
  across the whole system — not per-domain, not per-goal).
- It is backed by an **append-only ledger** with the XP delta baked in at
  award time; total and level are derived by folding it. Retuning therefore
  affects future events only.
- It **layers on top of** the structural rules (goal `slip_count`, required
  extension reason, 3-extension hard cap) rather than replacing them.
- The habit **shield** economy is separate and stays separate — an overdue
  Goal must never burn a Habit's shields.

What this ticket must settle:

- **Earn sources and rates.** Which events emit XP, and how much? Candidate
  sources: Task completed (weighted by priority?), Habit period completed,
  Habit streak milestone reached, Goal achieved (weighted by how long it
  ran, or by slip_count?), Open-ended Goal review completed on time.
- **Loss sources and magnitudes.** Goal overdue (one-off, or accruing per
  day?), each extension (flat, or escalating like the shield curve?), Goal
  marked Missed, Habit streak broken, Open-ended Goal review missed.
- **The level curve.** Linear, or escalating like the shield thresholds
  (10/25/50/100)? How many levels, and does the curve ever flatten out?
- **Can levels be lost?** Does XP loss demote you, or does level ratchet
  upward with only XP moving down? A demotion is the sharpest penalty
  available but also the most discouraging.
- **Does XP decay?** Idle weeks costing XP would keep the number honest
  about *current* momentum rather than lifetime accumulation — but decay
  punishes holidays, which the Habit `Paused` state deliberately does not.
- **Anti-gaming.** With a single user and self-set tasks, XP is trivially
  farmable by capturing trivial Tasks. Does that matter? Any daily cap?
- **Where it surfaces.** Dashboard only, or also in the Telegram bot and
  notifications? (Coordinate with
  [12 — Dashboard & heatmap](./12-dashboard-and-heatmap.md) and
  [07 — Notifications & motivational-nudge evolution](./07-notifications-motivational-nudges.md);
  those tickets own the presentation, this one owns the economy.)
- **Per-Area breakdowns — newly possible, not yet decided.**
  [02 — Categorization](../shipped/02-categorization-life-domain-taxonomy.md)
  D10 stamps an **Area** on every Ledger entry at award time, so
  "78% of my XP this month was Work" is answerable. The global
  single-number decision above is *unchanged* and still not up for
  renegotiation — but this ticket may now choose to expose per-Area
  *breakdowns* of that one number, and should say explicitly whether it
  does. Note this cuts at the risk named below: a global score is easy to
  ignore, whereas a breakdown showing your `Career` Area earned 4% this
  month is a specific, uncomfortable, actionable fact.

Worth naming the risk up front so the grilling can confront it: in a
single-user tool with no leaderboard and no external audience, an invented
score can become noise you learn to ignore. The design needs a reason the
number stays meaningful to *you*, or the honest answer may be a smaller
subsystem than a full RPG levelling curve.

### Settled since this ticket was written — [10 — Limits & allowances](../shipped/10-limits-and-allowances.md)

Two new events to price, and one firewall widened:

- **New earn source**: an Allowance period closing `met` — a day under the
  calorie Cap, a month under the spend Cap, a week hitting the protein
  Floor. Plus Allowance streak milestones, which mirror Habit ones.
- **New loss source**: a **breach** (10 D9). The breach is **binary for
  streak purposes**, but the **overshoot magnitude is recorded on the
  period**, so this ticket *may* price it proportionally if it wants to —
  that choice is deliberately left here, not made there.
- **The shield firewall is now three-way**: Goals, Habits and Allowances
  each keep their own pool (10 D10). An overdue Goal must not burn a Habit
  shield, and a blown calorie day must not burn either.
- Note the timing asymmetry when pricing: a breach *fires* mid-period but
  the period's **verdict settles at close**. Award at close, or the ledger
  can record a loss for a period that a shield then absorbs.

### Settled since this ticket was written — [03 — Backend & data architecture](../shipped/03-backend-data-architecture.md)

- **XP total and level are folded from the Ledger on every read**, with no
  stored total and no cache
  ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md)). Whatever
  economy this ticket designs, it prices events at award time and never
  writes a running total.
- **Ledger rows are the one thing that is never voidable** (03 D7). Items,
  Goals, Habits, Allowances and Entries all soft-delete; the Ledger is
  economy truth and stays immutable. A "correction" is a new compensating
  row, if this ticket decides corrections exist at all.
- **Amounts are scaled integers** where XP touches money
  ([LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)); XP
  itself is a plain integer with no unit.
- **Per-Area XP is available cheaply** — every Ledger row already stamps
  its Area (02 D10), and folding by Area is the same query with a
  `GROUP BY`.

## Settled since this ticket was written — [13 — Measured Goals](../shipped/13-measured-goal-reading-log.md)

13 created a **Reading** entity and deliberately left its economy open, so
this ticket inherits two questions:

- **Does logging a Reading earn XP?**
- **Is hitting a measured target a Ledger event?**

13 D5's reasoning is a warning worth weighing before answering. It refused to
streak a measured Goal because streaks reward *behaviour* and body weight is
an *outcome* — spending a shield on physiology is incoherent, and streaking a
±2 lb water swing trains you to weigh in at flattering moments. The same
argument transfers: rewarding the **reading** rewards logging, while
rewarding the **movement** rewards your metabolism, and only one of those is
a thing you did.

Note also that a Reading is not an Entry (**LVTM-0011**), so whatever the
Ledger does for Entries does not automatically apply here — it is a separate
pricing decision, not an inherited one.
