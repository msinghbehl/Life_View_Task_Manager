# 74 — Design: the classifier cannot see your open Tasks

Status: needs-decision — **documented only, deliberately not implemented**
Raised by: the user, 2026-09-12, from real use

> *"I had a telegram voice message earlier in the day to run the
> dishwasher and the tool logged it as a task to complete by tonight
> correctly, but then when I tried to say run the dishwasher again it
> created a new task rather than marking the open one as complete. Should
> I have said 'run the dishwasher complete' for it to mark it complete?"*

**Answer to the direct question: no, that would not have worked either.**
The only phrasing that completes a Task today is one naming its **id** —
`done 7`.

## What actually happened

```
item  7   Task  run the dishwasher   due 2026-09-12
item 11   Task  Run the dishwasher   (the duplicate)
```

## Root cause: the prompt context has no Items in it

`bot_ops/classifier_prompt.py::load_context` loads **Areas, Habits,
Allowances, measured Goals and Foods**. That is the entire world the model
sees. There is no Item list at all, so:

- it cannot know Task #7 exists, and a second "run the dishwasher" can
  only look like a brand-new capture;
- nothing about the message says "id", so the `action` operation — whose
  rule is *"use this only when the message explicitly references an
  EXISTING id"* — correctly does not fire.

Both halves behaved as specified. The gap is the **context**, not the
rules.

## Measured, not assumed

Run against the live classifier (read-only):

```
'run the dishwasher'              -> (nothing)
'run the dishwasher complete'     -> (nothing)
'finished the dishwasher task'    -> (nothing)
'mark run the dishwasher as done' -> UNCLASSIFIED  (held in the inbox)
'done 7'                          -> Action(done ...)
```

⚠️ **Only the id form works, and three of the four natural phrasings
produce nothing at all** — no Item, no action, no question. Silence is the
worst of the available outcomes: the user believes they logged a
completion and nothing records that they tried.

## ⚠️ A second, sharper finding: `done 7` resolved to HABIT 7

```
'done 7'  ->  Action(done, EntityRef(table=HABIT, id=7))
```

A bare number means an **Item** — `bot_ops/ids.py` is unambiguous about it
and parses it correctly. The model emitted `H7` instead, and the reason
follows directly from the same root cause: **habits are the only numbered
things it can see**, so a loose number gets attached to the id space it
has a list for.

**Not currently dangerous**, and the reason matters: every
`ActionOperation` is a `PendingConfirmation`
([04 D10](./../shipped/04-telegram-bot-evolution.md)), and the prompt
names the target in full — `Done Habit #7 "…"?` vs `Done Item #7 "run the
dishwasher"?` — so a wrong guess is visible before anything is written and
is declined with a tap. The safety net holds. But it means the id
convention is, in practice, unreliable for the one id space it was
designed as the default for.

## What a design has to answer

1. **Put open Items in the context?** The obvious fix, and it makes both
   symptoms go away. Costs: the prompt grows with every open Task, and it
   runs on *every message* — the whole per-message cost
   ([LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md)).
   Bounding it to open Items with a due date, or the N most recent, is
   probably necessary. Worth measuring the real token delta before
   deciding; with ~10 open Items it is likely negligible.
2. **Should name-matching complete a Task at all?** This is the real
   question, and it is not obvious. Completing by fuzzy name is exactly
   the hazard [ticket 36](./../shipped/36-bug-a-reading-went-to-the-wrong-goal.md)
   settled for Goals: a loose name must not override an explicit id, and
   matching needs **discrimination** (exactly one candidate) rather than
   best-guess. The same rule should apply here — and with a confirmation
   tap, since this closes a period and moves XP.
3. **The duplicate-capture problem is separate and survives a fix.** Even
   with Items visible, "run the dishwasher" is genuinely ambiguous between
   *complete the existing one* and *capture it again* — tomorrow's
   dishwasher is a real new Task. A Question ("Did you mean to complete #7,
   or add a new one?") is the honest response, and cheaper to get right
   than any heuristic.
4. **Fix the bare-number bias regardless.** Whatever else is decided, the
   prompt should state that a bare number is an Item id and that `H`/`A`/
   `G`/`E` are required for the others — it currently says so once, in
   passing, in the `action` spec.

## Related, and answered without a ticket

The user also asked why *"bought a walking pad"* has no checkbox in
`Anytime`. It is **item #6, kind `Note`**, not a Task — and
`TaskRow.completable` is `kind === 'Task'` by design: *"Ideas and Notes
never reach Done — they are promoted or deleted — so they get no checkbox
rather than one that always refuses."* Working as intended; the earlier
"Buy a walking pad" **Task** (#1) is `Done`. Worth noting only because two
near-identical bodies now exist in two different kinds, which is its own
small source of confusion.
