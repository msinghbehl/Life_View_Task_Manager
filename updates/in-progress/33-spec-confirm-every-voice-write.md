# 33 — Spec: confirm every voice-originated write

Status: ready-for-agent

Supersedes the backlog note of the same number. The open question it left
("should voice be treated differently from typing?") is decided below.

## The problem, concretely

A spoken "I ate three" and a spoken "I ate thirty" differ by one token,
and **you never see which one the model heard**. The write lands, and the
first you learn of it is a receipt for something you did not say. Typing
has no equivalent failure: the text is on screen before you send it.

Today only a *creation* confirms ([LVTM-0029](../../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)).
An `entry`, `completion`, `reading` or `item` is written the instant the
classifier returns (`bot_ops/execute.py::execute_operations`).

## D1 — The trigger is the input channel, not the operation kind

**Every write originating from a voice note waits for a ✅. Typed capture
is completely unchanged.**

Rejected alternative: confirming only operations that carry a *quantity*
(`entry`/`reading`), letting a bare `completion` land immediately. It is
defensible — a mis-heard number is the dangerous case — but it produces a
rule the user has to remember ("why did that one ask me and this one
not?"), and a `completion` resolved against the *wrong Habit* is a real
error too. One rule, no exceptions.

⚠️ 04 D10's "new-row operations land immediately" is **not** being
overturned. It was reasoning about typed capture, where the receipt is a
sufficient check because you already saw your own words. This decision
scopes that rule to the channel it was reasoned about.

## D2 — The prompt shows what was HEARD next to what will be WRITTEN

A confirmation that only shows the parsed result cannot catch a
transcription error, because the parse of a mis-heard sentence looks
perfectly reasonable. Both halves are required:

```
🎤 "logged thirty ounces of water"

Log 30 FLUID_OUNCES against Fluids (Fitness)?
Leaves 70 oz of 100 today.
        [ ✅ Run ]   [ ❌ Cancel ]
```

`bot_ops/transcribe.py` already returns the transcription verbatim and
deliberately does not clean it up, which is what makes this possible.

## D3 — The prompt names the resolved entity, never the raw text

This is the half the user actually asked for: *"whether the given voice
update should go into a task, goal, habit or allowance."* The prompt must
state the entity **kind, name and Area**, because that is what catches a
write resolved against the wrong target. `Fluids (Fitness)`, not `#3`.

## D4 — One batch, one prompt per operation

A single voice note may yield several operations (04's own example: "gym
done, $12 on lunch, call the dentist friday" is three). Each gets its own
confirmation, matching how `_reply_execution_result` already renders a
list of pendings. Do **not** invent a combined "confirm all" — 20 D2
settled that one question per bubble with its own keyboard is what keeps
a keyboard unambiguous.

## Implementation notes

- Thread a flag from `bot.py`'s voice branch through
  `bot_ops.dispatch.handle_inbound_text` into
  `bot_ops.execute.execute_operations`. Do not sniff for "did this come
  from voice" anywhere downstream — pass it explicitly.
- `PendingConfirmation.operation` widens again (it already carries
  `ActionOperation | CreateOperation`). `confirm_operation` must dispatch
  the new kinds to the same private executors `execute_operations` uses,
  so there is exactly one implementation of each write.
- ⚠️ An `EntryOperation` with empty `allowance_ids` must still produce the
  existing **Question**, not a confirmation — asking "which Allowance?"
  and asking "shall I write this?" are different questions and the first
  still comes first.
- The transcript has to reach the prompt builder. Carry it explicitly
  rather than stashing it in a module global.

## Validation gate

- [ ] A voice `entry` writes nothing until ✅; declining leaves no row.
- [ ] The prompt contains the verbatim transcript AND the resolved
      entity's name and Area.
- [ ] A **typed** entry/completion still lands immediately, with no
      prompt — proven by a test that would fail if the flag leaked.
- [ ] A voice note yielding three operations produces three prompts.
- [ ] A voice `entry` naming no Allowance still asks the existing
      Question rather than a confirmation.
- [ ] Full suite green; `ruff` clean; no file over ~300 lines.
