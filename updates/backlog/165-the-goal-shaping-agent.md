# 165 — The goal-shaping agent

Status: ready-for-human — design resolved, slices below need specs
Batch: goal-shaping agent. Decisions: [LVTM-0042](../../docs/adr/0042-the-agent-proposes-only-the-app-applies.md);
terms: **Change set**, **Re-shape**, **Standing fact** in `CONTEXT.md`.
Depends on: [164](164-design-cardio-is-part-of-training.md) for cardio lines only.

A chat agent — Claude desktop, over an MCP server — that re-shapes Goals,
Habits, Allowances, Tasks, Weights, Programs, Areas, XP rates and push
settings around what you want this month, quarter or year. "This month I
want my driver's licence and a GitHub cert" → it proposes what to add, cut
to fewer days, archive or re-weight to make room, and you approve.

## Resolved in the 2026-12-06 grilling

1. It **proposes, you apply**: one **Change set**, approved whole, lines
   deselectable.
2. **No new entity** for the horizon: it reads Goals.
3. Every line's **reason** quotes your log, your words in the chat, or a
   **Standing fact** — never outside knowledge as fact (only as a question).
4. **Re-shape**: a Goal lifecycle event queues a Check-in / Inbox question —
   no fifth push; it says "go ask", carrying no draft.
5. Surface: **Claude desktop + MCP**; the gate is in the app; **no apply tool**.
6. Scope: Goals, Habits, Allowances, Tasks, Weights, Program structure and
   whole Programs, Areas, `xp_rates`, push settings, Correction, Backfill,
   Standing facts.
7. **History** (Correction / Backfill) only on your word: the agent may spot
   a suspect record but asks; shown apart under *rewrites history*.
8. **Loads never**: weights and reps stay the LVTM-0033 fold; the agent may
   comment in prose.
9. A new Program is built **by interview**; exercises offered as questions.
10. Cardio joins Training — ticket 164.
11. Every line carries a computed **impact** (dry run through the real folds);
    any failing dry run refuses the whole set back to the agent.
12. **One pending set**; dry runs **re-run at approval**; changed impacts are
    marked and re-asked.
13. Approval is a **Telegram ✅** — no HTTP approve route; the MCP server is a
    **thin client** of the HTTP API, never opening `lifeview.db`.
14. Memory is **Standing facts**, written only through gated lines.
15. **Revert** = a new Change set of inverse lines; no in-place un-archive.

## Slices (each its own ticket when started)

1. **Change set core** — stored pending set, line kinds for Goal / Habit /
   Allowance / Task / Weight, dry-run impacts, refuse-on-fail, re-run at
   approval, one-pending rule. Python + pytest only.
2. **Review and approve** — web review screen (deselect, *rewrites history*
   section, marked changed impacts) + Telegram ✅ through the LVTM-0029
   callback; no approve route (test that asserts none exists).
3. **MCP server** — stdio thin client of the HTTP API: reads (Goals,
   commitments, folded adherence, applied sets, Standing facts) +
   `propose_change_set`. First end-to-end dogfood: the licence + cert month.
4. **Standing facts** — store, gated add/retire lines, dated citation.
5. **Re-shape** — lifecycle trigger, Check-in question kind, Inbox item.
6. **History lines** — Correction and Backfill as line kinds.
7. **Program lines** — structure edits and new Programs; coverage /
   equipment / availability impacts; never a load.
8. **System lines** — Areas, `xp_rates` (impact across every commitment the
   rate touches), push settings.
9. **Cardio lines** — [179](../in-progress/179-cardio-lines.md).

## Open, for slice specs

- The MCP read surface in detail (which folds, how much history).
- How the review screen is reached from the Telegram Receipt (deep link).
- Line ordering inside a set when lines depend on each other (a new Goal and
  the Habits linked to it).
