# 38 — UX: refusals leak internal row ids, and questions name no candidates

Status: ready-for-agent
Severity: medium — every one of these is a message the user reads at the
moment they are already blocked
Found by: three-week synthetic user simulation

## Four real messages, verbatim from the simulation

```
⚠️ Entry unit USD does not match allowance 5's unit COUNT
⚠️ habit 7 already has a live completion on 2026-09-25
❓ Which habit is "walk"? I could not match it confidently.
❓ 45 MINUTES on 2026-09-20 — which Allowance does this count against?
   Candidates: any Allowance
```

## D1 — a refusal must name the thing, not its row id

`allowance 5` and `habit 7` are primary keys. The user has never seen
them and has no way to resolve them from a phone. These read as internal
errors that leaked, which undermines the confidence the rest of the
receipt language works hard to build.

They should read `your "Dining out" Allowance` and `Gym`. The names are
already loaded at the point the message is built.

Source: these strings come from `core/` refusals (`core/entries.py`,
`core/habit_log.py:72`) which are surfaced verbatim by
`bot_ops/execute.py`'s per-operation `ValueError` catch. ⚠️ The fix
belongs at the **message** level, not by suppressing the catch — that
catch is what stops these becoming total silence, and must stay.

## D2 — "Candidates: any Allowance" is not a candidate list

It is placeholder text that reached production. Worse, it is *false* in
the observed case: the user has **no** Allowance measured in MINUTES at
all, so no answer to this question exists. The honest reply is that
nothing can receive it, and the useful reply names what *could*
("you have no Allowance measured in minutes — did you mean Gym?").

## D3 — an ambiguous Habit question should name what it is choosing between

`Which habit is "walk"?` was asked against a database containing
exactly two candidates, `Morning walk` and `Evening walk`. It knew
them and did not say them.

This is the one case in the whole simulation where the fix is obvious and
also unusually valuable: an ambiguous match with a small candidate set is
a natural **inline keyboard**, the same affordance ✅/❌ already uses. Two
buttons resolve it in one tap instead of a re-typed message.

⚠️ This does not reopen [LVTM-0009](../../docs/adr/0009-bot-records-events-web-configures.md).
Tapping to disambiguate *which existing Habit an event belongs to* is
recording an event, not configuring one — no field is being set.

## Worth noting

The behaviour underneath all four is **correct** — the system asked
rather than guessing, which is exactly 04 D2's rule and the reason the
simulation produced no bad writes here. This ticket is only about the
words.
