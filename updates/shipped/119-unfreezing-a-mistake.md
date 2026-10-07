# 119 — Un-freezing a mistake

Status: **shipped**
Asked for by: the user, 2026-10-06

> *"How do I un pause or unfreeze a daily habit that I froze by mistake,
> do we have that functionality?"*

Half of it:

```
API   DELETE /habits/{id}/pause/{pause_id}   ✓ shipped in 98
UI    <span>frozen</span>                     ✗ not a control at all
```

The capability existed and there was **no way to reach it from the app**.
`AI PM learning` was frozen for 2026-10-06 (own pause #16, reason "early
sleep") and the only undo was a terminal.

## ⚠️ I reintroduced the exact bug I was asked to remove

Ticket 90 exists because the gauge row could only ever add:

> *"`+` could add but nothing could take back, so a mis-tap or a wrong
> quantity could only be fixed from a terminal. An affordance that can
> only ever increase a number is not an affordance for logging, it is one
> for regret."*

Ticket 98 then shipped a freeze control whose frozen state was a static
`<span>` — the same one-way affordance, one component over, in the
component whose entire subject is a reversible act.

## Three causes, one of them undoable

A period reads "paused" for three different reasons and they are not
interchangeable:

| cause | undone by |
|---|---|
| its **own pause** | this row — the only one |
| a **whole-day freeze** (83) | un-freezing the day |
| the **rest-day rule** (103) | changing the rule |

⚠️ `pause_undoable_here` is true only when the own pause is the **sole**
cause. Frozen on a Saturday by both its own pause *and* the rest-day
rule, voiding the pause would leave the row frozen — the control would do
exactly what it said and nothing would change, which CLAUDE.md calls
worse than offering nothing. Pinned by
`test_an_own_pause_UNDER_a_rest_day_is_still_not_undoable`.

⚠️ Computed in `core`, never re-derived client-side from the three flags.
A client copy of that rule would drift.

The row now says which it is: `frozen ✕` (a button), `rest day`, or
`day frozen`.

## Three bad assertions of mine, in one sitting

⚠️ **A vacuous count.** `assert s.count("pause_undoable_here") == 2`
passed after a **single** insertion — the identifier appears once in the
field and once in its own doc comment. Only `StreakPanelItem` got the
fields; `RemainingGaugeItem` did not, and `tsc -b` caught what my
assertion had waved through. Count the *declaration*
(`"  pause_undoable_here?: boolean;"`), never the bare identifier.

⚠️ **A mutant that broke the build instead of the test.**
`if (false) {...}` made `pauseId` and `unfreeze` unused, `tsc -b` failed,
and the Playwright webServer never started — reported as
`Process from config.webServer was not able to start`, which is not a
test result at all. An inverted condition compiles and fails the right
test.

⚠️ **A mutant reported with no output.** The first run of mutant 2 was
grepped for `✘|passed|failed`, matched nothing, and I nearly recorded it
as bitten. A mutation with no observed failure proves nothing.

## Proof

```
MUTANT undoable ignores the other causes   1 failed
MUTANT the row goes back to a static label 1 failed  (after a compiling mutant)
python                                  3871 passed
e2e chromium + mobile                    319 passed
```
