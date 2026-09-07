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

---

# Implementation spec — covers tickets 38 **and** 40

Status: ready-for-agent

⚠️ [40](40-ux-a-backfill-receipt-never-names-the-day-it-wrote.md) is
specced here too, because both rewrite the same few strings in
`bot_ops/execute_writes.py`. Two agents editing those functions in
sequence would collide for no benefit. Ship them together.

## D1 (38) — translate ids at the boundary, never in `core`

There are ~20 refusals in `core/` carrying `habit 7` / `allowance 5` /
`goal 3` / `item 12`. **Do not rewrite them.** In a log an id is the most
useful thing a message can carry, and editing 20 call sites to thread
names in would be a large diff whose only purpose is presentation.

Translate at the one place a refusal becomes user-facing text. Add to
`bot_ops/` (its own small module):

```python
def humanize_refusal(conn: sqlite3.Connection, text: str) -> str
```

- Match `\b(habit|allowance|goal|item)\s+(\d+)\b`, case-insensitively.
- Look the id up **in the base table, not the `_live` view** — a refusal
  is quite often *about* a soft-deleted row ("habit 7 is soft-deleted"),
  and a lookup that returns nothing there would leave the id showing.
- Replace with the entity's name in quotes: `habit 7` → `"Gym"`.
  `item` uses its `body`, truncated to ~40 chars.
- ⚠️ If the row does not exist, **leave the text exactly as it was.**
  A refusal that survives to the user unchanged is a bad message; a
  refusal mangled into something misleading is worse.

Wire it into both places a `ValueError` from `core` becomes a message:
`bot_ops/execute.py`'s per-operation `except ValueError` and `bot.py`'s
`_handle_callback_query` `except ValueError`.

## D2 (38) — `"Candidates: any Allowance"` is placeholder text

`bot_ops/execute_writes.py:65`. When the classifier supplies no
candidates, compute them instead of printing a phrase that answers
nothing:

- If **no** live Allowance uses this unit, say so plainly — that is the
  true and useful answer, and the observed case (`45 MINUTES` against a
  database with no MINUTES Allowance):
  `❓ 45 MINUTES on 2026-09-20 — you have no Allowance measured in MINUTES.`
- If some do, name them.

⚠️ Filter to Allowances that have **started** — `core.allowances.started_by`
already exists for exactly this. Offering a candidate that would refuse
the Entry anyway is worse than offering none.

## D3 (38) — an ambiguous Habit question must name what it is choosing between

`bot_ops/execute_writes.py:115` asks `Which habit is "walk"?` against a
database that contains exactly two plausible answers and names neither.

Resolve candidates by loose name match against **live** Habits (reuse the
containment-either-way idea already in
`bot_ops.execute_writes._names_corroborate`; extract it if that is
cleanest, do not write a third copy). Name them:

```
❓ Which habit is "walk" — "Morning walk" or "Evening walk"?
```

With no candidates at all, keep it honest: say nothing matched.

**Out of scope: inline keyboard buttons.** The ticket floats them and
they would be better, but they need a new pending-confirmation kind that
round-trips a *choice* rather than a yes/no, and that is its own ticket.
Naming the candidates is the part that costs nothing and fixes most of
the pain. Say so in the ticket rather than silently dropping it.

## D4 (40) — a receipt names the day when the day is not today

`_execute_completion` and `_execute_entry` both write to a date that may
not be today, and neither says which.

```
✅ Gym done — Tue 15 Sep (backfilled) — streak 2
```

⚠️ **Only when it differs from `today`.** Adding the date unconditionally
is noise on the ~95% of captures that are same-day, and this project's
receipt language is deliberately terse.

Format `%a %-d %b` (e.g. `Tue 15 Sep`). Do the same for a backdated
Entry, which takes `occurred_on` on the identical pattern.

A future date is not reachable here (`create_entry`/`log_completion` both
refuse one), so only the past needs wording.

## Tests — each proven by reintroducing the bug

1. **Ids are translated.** Log a completion twice; assert the second
   reply names the Habit and that the string `habit ` followed by digits
   does **not** appear.
2. **An unknown id is left alone.** Feed `humanize_refusal` a message
   naming an id that does not exist; assert the text is returned
   unchanged. ⚠️ Must fail against an implementation that substitutes a
   placeholder or raises.
3. **A soft-deleted entity still resolves** (D1's base-table rule). Assert
   a refusal about a deleted Habit names it. This fails against a
   `_live`-view lookup.
4. **No Allowance in that unit** → the reply says so and does not print
   `any Allowance`.
5. **Candidates are named** when Allowances of that unit exist, and an
   unstarted one is excluded.
6. **The Habit question names its candidates.**
7. **A backfilled completion names the date; a same-day one does not.**
   Two assertions, one fixture — the second is what stops the fix
   becoming unconditional.
8. **A backfilled Entry names the date.**

## Out of scope

- Rewriting refusal text inside `core/` (D1).
- Inline keyboards for disambiguation (D3).
- The multi-receipt volume of a meal — that is
  [43](../backlog/43-ux-one-meal-produces-four-receipts.md).
