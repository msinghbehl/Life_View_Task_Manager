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
  [05 — Web UI & views spec](./05-web-ui-views-spec.md) and
  [07 — Notifications & motivational-nudge evolution](./07-notifications-motivational-nudges.md);
  those tickets own the presentation, this one owns the economy.)

Worth naming the risk up front so the grilling can confront it: in a
single-user tool with no leaderboard and no external audience, an invented
score can become noise you learn to ignore. The design needs a reason the
number stays meaningful to *you*, or the honest answer may be a smaller
subsystem than a full RPG levelling curve.
