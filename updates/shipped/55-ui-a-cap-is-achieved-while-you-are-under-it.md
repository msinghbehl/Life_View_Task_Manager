# 55 — UI: a Cap is achieved while you are under it

Status: shipped 2026-09-07
Decided by: the user, reversing [52](52-ui-show-what-was-completed-not-only-what-is-left.md) D2

> *"as long as it's below the ceiling limit, it should be green and slowly
> inching towards the ceiling but count as ceiling achieved as long as it
> is less than... floor only counts when it is met or exceeded"*

## The reversal, and why the user is right

Ticket 52 D2 excluded Caps from every "done" ratio, on this argument:

> *"You do not complete a calorie limit; you stay inside it. Counting one
> as 'done' at 9am because you have not eaten yet would be the same
> backwards reading the fill bar had."*

That argument is wrong, and worth recording why rather than quietly
flipping the code.

It treated "under the ceiling" as *not yet failed* — a null state waiting
on the day to end. But staying under a Cap **is the thing succeeding**,
and unlike a Floor it is true at every moment rather than only once a
threshold is crossed. A Floor is a debt you pay down; a Cap is a promise
you are keeping continuously. The old rule showed a person keeping every
promise a score of zero.

## D1 — both directions are achieved, at opposite ends of the same bar

```
cap   → achieved while remaining >= 0
floor → achieved once   remaining <= 0
```

Same comparison, opposite sign, because the bound means opposite things.

⚠️ The bar still **fills as you consume** ([47](47-ui-a-gauge-bar-should-fill-as-you-log.md)),
so a Cap shows green *and* fills toward its ceiling: the colour says you
are succeeding, the fill says how much room is left. Those are different
questions and the row now answers both at once.

Verified across the range, reading the shipped stylesheet's computed
colours rather than assuming them:

```
Caffeine (fresh, 3 of 3 left)   3      bar   0%   GREEN
Caffeine (2 of 3 used)          1      bar  67%   GREEN
Caffeine (exactly at the cap)   0      bar 100%   GREEN   <- equal counts
Caffeine (over)                +2      bar 100%   RED
Protein (under the floor)    66 g    bar  56%   amber   <- not yet
Protein (met and exceeded)  +20 g    bar 100%   GREEN
```

The third row is the one the wording turns on: *"as long as it is equal
to or below"*. At exactly the ceiling you have not breached it, so it
stays green.

## D2 — the ratio needs no qualifier any more

52 D3 had to label the Allowances count `0/4 floors met`, because only
Floors were countable and a ratio over fewer things than the list shows
reads as a miscount. Every Allowance is countable now, so it is plainly
`4/6 ok`, with breaches called out separately (`· 1 over`).

## Note on LVTM-0028

That ADR reserves `--good` for "the empty-and-complete wins". A Cap being
kept is such a win — this widens what counts as one, and does not spend
the token on anything weaker. A Cap that is **over** is still `--bad`,
which is the reservation that actually matters.
