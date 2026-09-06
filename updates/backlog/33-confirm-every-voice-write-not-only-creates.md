# 33 — Confirm every voice-originated write, not only creations

Status: needs-triage

## What

A spoken message should say which entity it is about to touch — Task, Goal,
Habit or Allowance — and wait for a ✅ before writing.

Half of this now exists.
[LVTM-0029](../../docs/adr/0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)
made a **creation** always confirm, on a prompt naming every permanent
field. But an ordinary update still lands immediately: an `entry`,
`completion` or `reading` is written the moment the classifier returns
(`bot_ops/execute.py::execute_operations`), with only a receipt afterwards.

That is correct for *typed* capture — 04 D10 made new-row operations land
immediately on purpose, and the receipt states the resulting figure so a
mistake is visible in the same second. The open question is whether **voice**
should be treated differently.

## Why voice may deserve a different rule than typing

⚠️ The argument for confirming voice writes is **transcription error**, not
classification error. A typo is visible as you type it; a mis-heard voice
note is not, and the first you learn of it is a receipt for something you
did not say. "Ate three" → "ate thirty" is one token, silently wrong, and
lands as a real Entry against a real Allowance.

The argument against is friction: the whole point of voice capture is
hands-free logging at the gym or the till, and a confirmation tap costs
exactly the hands-free-ness it was for.

**A possible split worth evaluating rather than assuming:** confirm a voice
write only when it carries a *quantity* (`entry`, `reading` — where a
mis-heard number is silently plausible), and let a bare `completion` land
immediately (where "done" is hard to mis-hear into something else, and the
receipt catches it).

## Notes

- The machinery is already there — `PendingConfirmation` now carries both
  `ActionOperation` and `CreateOperation`, and widening it further is
  mechanical. The work here is the *decision*, then the prompt text.
- Whatever is chosen must show the resolved target, not the raw text: "Log
  3 COUNT against **Eat fruit** (Fitness)?" — naming the entity is the
  point of the ticket, and it is what catches a mis-resolved Allowance.
- Related: `bot_ops/transcribe.py` returns the transcription verbatim and
  deliberately does not clean it up. If a confirmation prompt is added, it
  should show what was *heard* alongside what will be *written*, so a
  transcription error is visible as such.
