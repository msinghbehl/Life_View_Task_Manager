# 88 — Bug: Last Call nagged about a paused commitment

Status: **shipped**
Reported by: the user, 2026-09-18

> *"The Telegram bot function that gives the last call for the day doesn't
> know that protein and fruit floor is frozen. I think we need to ensure
> our internal systems talk to each other, so if we freeze or change
> something, other relevant systems know that things have changed and act
> accordingly."*

## ⚠️ The diagnosis is the second half of that sentence

The bug is not "Last Call forgot about pauses". It is that
`last_call` **re-implemented** *"is this due tonight"* instead of asking
the fold — `_habit_at_risk_tonight` and `_allowance_at_risk_tonight` each
walk schedules and completions themselves. A second copy of a rule `core`
already owns, which then drifted the instant pauses existed.

The audit proves the point. Of sixteen notifier modules, the two that
*mention* pauses (`backfill_candidates`, `period_close`) mention them only
in comments — and they were **never wrong**, because they read
`period_outcomes_for` and the fold already handles pauses. The modules
that broke are exactly the ones that re-derived:

| Module | Reads | Correct? |
|---|---|---|
| `backfill_candidates`, `period_close` | the fold | ✅ always |
| `checkin` | the fold | ✅ always |
| `reminder` | Task due dates | ✅ (pauses don't cover Tasks, by design) |
| **`last_call`** | **its own re-derivation** | ❌ |
| **`facts.allowance_pace_warnings`** | **its own re-derivation** | ❌ |

`facts` was the same bug the user had not hit yet: a paused *weekly*
Allowance would still be announced as "on track to miss".

## The fix

Both now use `is_paused_on` — the single predicate added in ticket 87,
which already accounts for a per-entity pause **and** a whole-day freeze
through one loader.

Nagging about something deliberately set aside is worse than saying
nothing: it makes the pause look broken, and it trains the user to ignore
the one push whose whole job is to be worth reading.

## ⚠️ The guard is structural, because the next omission will be elsewhere

A test that only checked Last Call would be fixing this instance rather
than the class. So the guard asserts the **whole notifier stays quiet on a
frozen day** — against the top-level builders, so a surface added later
that re-derives due-ness fails here instead of reaching the user.

⚠️ With a control test beside it (*"without a freeze there is plenty to
say"*), because a silence assertion passes trivially against a notifier
that is simply broken.

⚠️ And an over-correction test: one paused Allowance must not silence its
unpaused neighbour. Suppressing everything would be a worse bug than the
original nagging.

## ⚠️ Three times the test was wrong, not the code

Worth recording, because each wrong version would have "fixed" correct
behaviour:

1. *"the push never mentions a paused entity"* — but the context bubble
   legitimately reports **"Protein's streak broke on 2026-09-19"**.
   Freezing today does not erase Saturday.
2. *"no question names it"* — but a Backfill for **2026-09-01** is a
   repair for a day that was never frozen.
3. comparing `build_checkin` before and after — but that builder
   **records what it sent** (the dedupe), so calling it twice yields
   different questions for reasons unrelated to freezing.

The correct claim turned out to be narrower than any of them: **Check-in
is a morning push about the past; Last Call is the evening push about
today. Only the second may be silenced by today's freeze.** The final test
compares the *pure* candidate builder and asserts the freeze leaves the
past alone.

## Verified — mutation-proven in both directions

| Mutation | Caught by |
|---|---|
| Drop the habit pause guard | 2 failures |
| Drop the allowance pause guard | 3 failures |
| Suppress everything (over-correct) | 3 failures |
| Drop the pace-warning guard | 2 failures |

- 3072 Python tests pass (10 new), ruff clean.
- Against the user's **real** data: `Protein at_risk=False`,
  `Fruit servings at_risk=False` — tonight's Last Call will leave both
  alone.

## The general rule this ticket earns

**Anything asking "is this owed right now" must read the fold, or the one
shared predicate — never re-derive it.** Re-derivation is invisible while
the rules are simple and silently wrong the moment they are not. Pauses
were the change that exposed it here; the next one will expose whatever is
still re-deriving.
