# 74 — Design: the classifier cannot see your open Tasks

Status: **built 2026-11-06** on branch `ticket-74-open-tasks`, awaiting the live-model check and the commit OK — see *Decisions* and *Built* below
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

## Decisions (2026-11-04, `/grill-with-docs`)

Re-measured first: the live DB has **0 open Tasks** (14 done), so the
context cost in (1) is negligible today and stays small at any plausible
size (~10 tokens a line).

**D1 — Every open Task enters the context, uncapped.** `load_context` adds
`kind = 'Task' AND status = 'Open'` from `item_live`, one line each:
`7: run the dishwasher (due 2026-11-04)`, no suffix when dateless. Ideas and
Notes are excluded: they never reach Done, so they can never be a candidate.
**No cap**, deliberately: a cap silently drops the oldest Tasks, and a
`done` for one of those becomes exactly the duplicate capture this ticket
exists to fix. Revisit only if the open count ever nears ~200.

**D2 — A name may complete a Task only on exactly one candidate, and always
behind ✅.** Ticket 36's discrimination rule, applied to Tasks. Completion
moves XP and closes a Task, so it is a `PendingConfirmation` like every
other `ActionOperation`, never a direct write.

**D3 — The model nominates; code decides.** The model returns **every**
plausible open-Task candidate id it sees, never a single best guess. Code
re-checks each against the live DB (a live, `Open`, `kind = 'Task'` row)
and drops the rest. Then:
- **one** valid candidate → the ✅ prompt, quoting the **stored** name and
  due date (`Done Task #7 "run the dishwasher" (due 2026-11-04)?`), never
  the model's paraphrase;
- **two or more** → ask, one button per valid candidate, naming each;
- **none** → ordinary handling: a capture if the model produced one,
  otherwise ticket 41's "nothing logged … /retry".

"Exactly one" is enforced by code, so a model that over-nominates can only
produce a question, never a wrong completion.

**D4 — Ambiguity never holds a capture hostage.** `state.PENDING` is
in-memory, so anything that withholds a capture until a tap can lose it on
a restart, breaking the inbox's "never dropped" promise. Split by the
message's intent as the model reads it:
- **Completion-phrased** ("done …", "finished …", "ran the dishwasher") with
  candidates → D3's ✅ / ask. Nothing is written until the tap, which is
  safe: an unconfirmed completion loses nothing.
- **Reads as a new to-do** while a matching open Task exists → **capture
  immediately**, as today, and the receipt carries one button when there is
  **exactly one** valid candidate:
  `📝 Added #15 "run the dishwasher" · #7 is still open — [That was #7: mark it done]`.
  The tap completes #7 and soft-deletes #15 (never a hard delete). With two
  or more candidates there is no button: the capture stands, and the web is
  where to sort it out.
- The button's callback is **stateless**: a new namespace (e.g.
  `dup:<new_id>:<task_id>`) routed in `bot_transport/callbacks.py` before
  the `state.PENDING` lookup, the same as `reminder_done:` (ticket 99). It
  survives a restart. On tap, both ids are re-validated (#7 still open, #15
  still live and untouched); if either has moved, it answers why and writes
  nothing.

**D5 — Ids are shown the way they are typed, and an exact id skips the
model.**
- `build_prompt` renders `H7: Gym`, `A13: Protein`, `G2: Weight`, and Tasks
  as bare `7: …`. No bare number in the prompt names anything but an Item.
  This is the root cause of `done 7 → H7`.
- A message that is **only** a verb from `ActionVerb` plus one reference,
  optionally followed by a `YYYY-MM-DD` argument (`done 7`, `done H3`,
  `void E19`, `pause A5 2026-11-07`), is parsed in code with
  `bot_ops.ids.parse_ref` and becomes the same `ActionOperation` and ✅
  prompt, **without a model call**. The id grammar stays in one place
  (`ids.py`). Anything else, including natural-language arguments
  ("pause A5 friday"), still goes to the model.

**(5) Silent no-ops — already answered**, by ticket 41: an empty
classification holds the text and replies "nothing logged … /retry".
Re-confirmed in `bot_transport/messages.py`; no change.

### Acceptance (each test proven by reintroducing the bug)
- `done 7` resolves to Item 7, via the fast path, with no model call (spy on
  the `ModelCaller` actually called from the bot path).
- The rendered prompt contains no unprefixed Habit, Allowance or Goal id.
- A model response nominating a deleted, Done or non-Task id never
  reaches a ✅; two valid nominations ask, never complete.
- A capture with one open match lands **immediately** and carries the
  `dup:` button; a tap after a simulated restart (empty `state.PENDING`)
  still completes #7 and soft-deletes the new item; a tap after #7 was
  completed elsewhere writes nothing and says so.
- The live classifier, re-run read-only on the four phrasings measured
  above, now produces a ✅ or a capture-with-button for each: never silence.

## Built (2026-11-06)

New modules, because `classifier_prompt.py` sat at its pin and
`classifier_parse.py`/`execute.py` at 294/299:
- `bot_ops/open_tasks.py`: loads open Tasks (D1), the `task_done` prompt
  section, checks nominations against the live list, and builds the choice
  question and the repeat offer (D3, D4).
- `bot_ops/classifier_lists.py`: every context list rendered as typed:
  `H7`, `A13`, `G2`, and a bare number for an open Task (D5). Moving the
  lists here took `classifier_prompt.py` from 410 to 406, so its pin was
  lowered.
- `bot_ops/exact_ref.py`: `done|void|delete|pause` + one id, optionally a
  `YYYY-MM-DD` for `pause`, is parsed in code. It is called at the top of
  `classify_message`, so `/retry` takes it too.
- `bot_ops/task_buttons.py`: the stateless `taskdone:<id>` and
  `dup:<new>:<task>` callbacks. Both re-check every row before writing.

Also changed:
- `bot_ops.ids.table_id` accepts `"H7"` in `habit_id` (and the matching
  prefix in the other numeric fields), and refuses a wrong prefix.
- `Receipt`/`Question` carry stateless `buttons`.
- The ✅ prompt for a Task reads `Done Task #7 "…" (due …)?`.

**Proof:** `tests/test_74_the_classifier_sees_open_tasks.py` (32 tests,
through `handle_message`/`handle_callback_query` wherever the bot path
exists). 11 mutants were applied and all 11 were caught. Full check:
4072 passed.

**Live model (2026-11-07)**, read-only on a copy of the live DB with one open
Task, "run the dishwasher". All four measured phrasings, plus "ran the
dishwasher", now return `Done Task #16 "run the dishwasher" (due 2026-11-06)?`;
none is silent. A bare "run the dishwasher" is read as a completion rather
than a repeat, which is safe under D4: an unconfirmed ✅ writes nothing.
Four phrasings that read as a new to-do ("run the dishwasher again
tomorrow", "add a task: …", "need to … tonight", "remind me to …") each
captured #17 at once with the `dup:17:16` button.
