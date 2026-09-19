# 86 — Bug: `pause` dropped its end date and never said so

Status: **shipped**
Found by: the user's question, 2026-09-18

> *"Now if I had to freeze just the protein and fruit serving allowance
> today, how would I go about it?"*

An ordinary how-do-I. Answering it properly meant trying the phrasings,
and two defects fell out that had been in the per-entity `pause` path
since it shipped.

## ⚠️ 1. A named end date was silently discarded

```
pause A13 2026-09-18   ->  Action(pause allowance#13, argument=None)
```

Reproduced **3/3** against the live classifier. `argument=None` means
*pause indefinitely*. **One day requested, forever applied.**

The cause is in the classifier spec, which declared:

```
"argument": str or null
```

…and never said what it held for `pause`. So a date in the message was
read as noise. (Curiously the *by-name* phrasing guessed right, which is
worse than a consistent failure: it made the behaviour look fine
depending on how you asked.)

## ⚠️ 2. The confirmation could not tell the two apart

Both rendered identically:

```
Pause Allowance #13 "Protein"?
```

A ✅ that reads the same for *today* and for *forever* is not a gate. The
receipt afterwards did say "until 2026-09-18" — but by then it is written,
and for the indefinite case there is nothing in the wording to notice.

Now:

```
Pause Allowance #13 "Protein" until 2026-09-18 (inclusive)?
Pause Allowance #5 "Dining out" INDEFINITELY, with no end date?
```

⚠️ `inclusive` is stated because *"until the 18th"* can mean through it or
up to it, and the difference is a whole day of obligations.
⚠️ `INDEFINITELY` is shouted because it is the more consequential of the
two and must never be the quiet default — it is exactly what the bug
above produced for a request that named a date.

## 3. `pause <name> today` produced nothing at all

```
pause protein today                       ->  []          (3/3)
pause protein and fruit servings today    ->  two ops     ✓
```

The spec said *"use this only when the message explicitly references an
EXISTING id"*, so a name should never have worked — yet the plural form
did. The rule was being followed inconsistently, which is the worst of
both.

Since the live Habit and Allowance lists are already in the prompt with
their ids, resolving a name there is safe **and** it is how a person
actually speaks. Permitted now, with ticket 36's discrimination rule
attached: the name must match **exactly one** entry, or emit nothing and
let the user be asked — never a guess.

⚠️ And the spec now distinguishes the two acts explicitly, because they
are one word apart: *"pausing ONE named Habit/Allowance is an `action`;
stopping the WHOLE day is a `freeze`."*

## Verified against the live classifier

All stable 3/3:

```
pause protein and fruit servings today  ->  #13→2026-09-18, #2→2026-09-18
pause A13 2026-09-18                    ->  #13→2026-09-18      (was None)
pause protein today                     ->  #13→2026-09-18      (was nothing)
pause dining out                        ->  #5→None (indefinite — correct)
pause H16 today                         ->  #16→2026-09-18
freeze today                            ->  Freeze(2026-09-18)  (not swallowed)
```

End-to-end on a **copy** of the live database, the pause is properly
isolated — only the two named Allowances change:

```
Protein          met      ← already over its floor today
Fruit servings   paused
Calories         met
Fluids           met
```

⚠️ `Protein` reading **`met` rather than `paused`** is not a miss: the
150 g floor was already satisfied, and LVTM-0024's *"met wins over
paused"* keeps the credit. Pausing something you have already done does
not take the reward away — the same rule that makes a frozen day still
earn.

## Verified — mutation-proven

| Mutation | Caught by |
|---|---|
| Revert to the duration-less prompt | 5 failures |
| Say "until X" but stay silent about indefinite | 1 failure |
| Leak the duration onto every verb | the `delete` test |
| Drop the `argument` documentation from the spec | 3 failures |

The third guards a real hazard: the new branch edits the prompt string
with `prompt[:-1]`, and applied to the wrong verb it would corrupt
`delete`/`promote`/`extend`.

- 3052 Python tests pass (10 new), ruff clean. Bot restarted.
- ⚠️ The user's live data is untouched: **0 freezes, 0 live allowance
  pauses, 0 live habit pauses.** Everything was exercised on `VACUUM INTO`
  copies.
