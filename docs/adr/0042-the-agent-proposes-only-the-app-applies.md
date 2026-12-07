# LVTM-0042 — The agent proposes; only the app applies

Decided 2026-12-06 in a grilling session on the goal-shaping agent.
**Widens [LVTM-0029](./0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)**
from one creation to a set, **amends
[LVTM-0035](./0035-the-volume-band-audits-the-program-it-never-generates-it.md)**
(a Program may now be built, by interview, behind the gate), and **leaves
[LVTM-0033](./0033-progression-is-a-fold-not-a-coach.md) standing**: loads stay the fold.

**A chat agent in your own client (Claude desktop, over MCP) may draft a
whole re-shaping of your commitments — creates, Supersedes, Archives — as one
Change set. It has no tool that writes configuration. The Change set is
stored pending in Life View, and only a Life View screen, showing every line
with its permanent fields and its reason, applies it: the whole set, with
lines deselectable first.**

```
MCP tools:   read Goals / commitments / folded adherence   ->  free
             propose_change_set                            ->  stored, PENDING
             (no apply tool exists)
Life View:   approval screen  ->  whole set, per-line deselect  ->  writes
```

## Why the gate is not the client's tool prompt

Claude desktop asks before a tool runs, but it shows a JSON blob, not each
permanent field, and "always allow" turns it off for good. LVTM-0029's
friction is the field-by-field statement and the ✅ that acknowledges it;
a client-side permission prompt carries neither, and is outside this
project's control. So the gate lives in app code, where the model cannot
reach it, and the agent is safe to run with every tool always-allowed.

## Why every reason must cite the log or the chat

The user asked for "a life coach" — judgement about what fits. LVTM-0033 and
0035 refused model judgement over *numbers* because it cannot be checked
against the log. Here the judgement is the feature, so the discipline moves
to the **justification**: each line's reason quotes a folded figure from your
own log or something you said in the conversation. Outside knowledge
("a driving test takes ~20 hours of practice") may only be asked as a
question, never asserted. A half-kept Habit is the cheapest one to shrink,
and the log already knows which those are.

## Considered and refused

- **The agent writes, you undo.** Nothing here undoes cleanly: an Archive is
  dated, a Supersede lands at the next boundary, and the economy prices the
  versions in force. The wrong change has re-shaped tomorrow before you see it.
- **Low-stakes lines land directly.** Re-admits the model deciding which of
  its own writes are safe — the call LVTM-0029 refused.
- **An in-app agent** (web/Telegram chat on `model_caller`). Would let a
  **Re-shape** arrive with its draft ready, at the cost of owning a chat UI
  and an agent loop. Not refused for good: the Change set is app-side, so a
  second authoring surface can be added without changing it.
- **A capacity model** (minutes per Habit, a weekly hours budget). A number
  guessed once and never maintained; the agent asks for hours in the chat
  when it matters. Revisit if that question recurs.

## History may be rewritten only on your word

A **Correction** or **Backfill** line is grouped apart on the approval screen
as *rewrites history*. The agent may read the log for suspect records — a
coach that never looks back is no coach — but a suspect value is
indistinguishable from a change of mind (2400 → 2100 is a typo *or* a
tightened Cap), so it surfaces as a question, and the line's reason is your
answer. This keeps the glossary's rule that the app never infers Correction
versus Supersede: the agent notices, you assert.

## The app proves each line before you see it

Every line is dry-run through the real folds, and its **impact** — the Streak
it ends, the Best it moves, the history it re-files, the XP it re-prices
across every commitment the rate touches, the Coverage of a Program — is
printed beside it. The impact is Python, not prose, so it is the one part of
the screen the model cannot soften. If any dry run fails (an invalid field,
a refused edit such as a schedule-kind switch sent as a Supersede), the whole
set is refused back to the agent as a tool error and never shown.

## Approval has no HTTP route

`api.py` has no authentication (LVTM-0005: the tailnet is the boundary), and
the agent's own client may hold a shell — a Claude Code session in this repo
knows the API and has `curl`. A web approve button would be a
`POST /approve` any such agent could call while being helpful, and a rule in
a prompt is not a gate. So the web screen only *reviews* (and deselects,
which edits the pending set and is harmless); the approval is a ✅ on a
Telegram **Receipt** to your own "review" action, through the bot's existing
LVTM-0029 confirmation callback. That callback arrives from Telegram to the
bot's long-poll: nothing on the tailnet can forge it, and no model holds a
Telegram client.

The MCP server is a **thin client of the HTTP API** and never opens
`lifeview.db`: every write it can make — `propose_change_set` — passes the
same `core/` validation the web UI does, and no SQLite handle lives in the
model's process.
