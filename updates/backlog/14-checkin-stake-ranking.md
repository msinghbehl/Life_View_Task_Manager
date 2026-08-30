# 14 — What "stake" means when ranking the Check-in's three questions

Status: ready-for-agent
Type: wayfinder:grilling

Blocked by: [07-notifications-motivational-nudges](../shipped/07-notifications-motivational-nudges.md) ✅

## Question

[07](../shipped/07-notifications-motivational-nudges.md) D9 caps the
**Check-in** at three answerable questions and ranks them by *"what stands
to lose the most today"* — but never defines the comparison. This ticket
owns that function.

It matters more than its size suggests: the Check-in is the most-read
surface in the product, and this ordering decides what you see every
morning. Everything below rank 3 is behind a `+N more →` link, which is to
say mostly unseen.

### The obvious answer is a trap

Reuse the economy. [LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md)
already prices every pre-committed thing you could fail to do, so *forgone
XP* looks like a ready-made stake — same numbers, no new concept,
as-of-date correct.

⚠️ It does not work as stated.
[LVTM-0014](../../docs/adr/0014-structure-punishes-the-economy-rewards.md)
deliberately gives **overdue Goals no XP cost at all**, because structure
already punishes them. Rank on forgone XP and an Overdue Goal scores
**zero** — it would never reach the top three, and would be silently
buried forever behind the `+N more` link. The one question 01 designed to
demand an answer becomes the one you are never asked.

So either stake is *not* forgone XP, or it is forgone XP plus something
that re-floats the structurally-punished cases — and that something needs
a principle, not a fudge factor.

### What has to be ranked against what

The Check-in's questions are not commensurable on their face:

- A **Habit** whose period closes tonight, carrying a 47-day streak and two
  shields.
- A **Habit** backfill from yesterday (already closed — the answer changes
  the record, not the outcome).
- A **Goal** 4 days overdue, 1 extension used. And one 40 days overdue with
  all 3 spent, where only Achieved or Missed remain.
- A **Review** due on an Open-ended Goal — the second missed one flags it
  **Stalled**.

### Open sub-questions

- Is stake a single scalar, or a **tiered** sort (can-still-act-today
  first, then magnitude within the tier)? Note 10 D9's principle argues for
  the tier: a nudge is worth most when it can still change the outcome, and
  a backfill question by definition cannot.
- Does an **aging** Overdue Goal rise or fall? 07 D9 assumed it *fades*, on
  LVTM-0014's logic. But a Goal on its last extension is arguably the
  highest-stake question in the system — the two readings point opposite
  ways and the ticket should pick one deliberately.
- Do **shields** lower a Habit's stake (the streak is protected, so less is
  at risk) or leave it unchanged?
- Is the ordering stable day to day, or may it churn? A list that reorders
  every morning is harder to learn than one that does not.
- Does the **Last Call** use the same function? It carries only the
  at-risk set, so it may need no ranking at all — or the same one.

### Constraints inherited

- **Nothing derived is stored** ([LVTM-0006](../../docs/adr/0006-nothing-derived-is-stored.md))
  — the rank is computed at send time, every time, from folds.
- **As-of-the-date lookups** for any rate or weight consulted
  (LVTM-0013) — never as-of-now.
- The **cap is three** and is not up for renegotiation here
  ([LVTM-0015](../../docs/adr/0015-a-push-is-a-question.md)); this ticket
  decides the order, not the size.
