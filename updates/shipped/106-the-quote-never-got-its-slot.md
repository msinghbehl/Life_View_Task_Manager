# 106 — The quote never got its slot

Status: **shipped**
Asked for by: the user, 2026-09-27

> *"I also want a good motivational quote in the morning too."*

Ticket 105 claimed the quote was "already there, already rotating, just
gated behind having problems". Only the second half was true.

## The cause

```python
def pick_and_record_quote(conn, slot, today):
    derived = best_ever_line(conn, today)
    if derived is not None:
        return derived          # <- returns here, essentially every day
    row = _pick_live(conn, "quote")
```

07 D4 preferred derived history over a canned quote — *"not a library at
all"* — which was right when the trailer was the **only** place derived
history could appear. `best_ever_line` wins on any day with a live
personal best, and for someone on a long streak that is nearly every day.

The proof is unambiguous:

```
SELECT COUNT(*) FROM motivation_shown;   ->  0
```

**Zero. In 21 days, not one of the 81 quotes had ever been sent.**

Ticket 105 then made it worse rather than better: the reflection now
carries derived history in more detail, so the morning said *"16 things
on Sep 22 — your biggest day yet"* and *"🔥 Weigh in: 21 days running —
your best ever"* in consecutive lines, while the quote still got nothing.

## The fix

`prefer_derived=False` at both push sites. The default stays `True`, so
the function's documented behaviour is unchanged for any other caller;
the reasoning lives at the call site, where the thing that changed
(ticket 105 taking over derived history) is visible.

The same applied to `pick_and_record_clip` — on a long streak the derived
line won every evening too, so the Last Call's motivational **clip** had
never played either. Fixing only the morning would have left the
identical bug alive one function away.

## ⚠️ A test of mine was passing for the wrong reason

105's `test_the_quote_arrives_on_a_perfect_day` asserted only that the
trailer had *more lines than the reflection*. It passed — because the
extra line was `best_ever_line`, with no quote involved and an empty
library in the fixture. A test named for a quote, green, with no quote
anywhere near it.

It surfaced only because removing the derived line made it fail. It now
seeds a quote and asserts that quote's own words, and a second test pins
that a live personal best no longer costs the quote its slot.

## ⚠️ I wrote to the live database while previewing

Rendering tomorrow's push to check the fix used a writable connection.
`build_checkin` records its candidates as sent, so the preview left:

```
motivation_shown    quote #3 marked shown on 2026-09-28
notifications_sent  backfill_habit @ 2026-09-28T08:00
```

The second would have **silently suppressed** tomorrow's real "Did you
actually do Cook dinner?" question. Both future-dated rows were deleted
after a backup. Previews belong on a `VACUUM INTO` copy; this one did not
get one.

## What it sends now

```
=== MORNING ===
  ☀️ Good morning.
  ? Did you actually do "Cook dinner" on 2026-09-27?
  Level 12 · day 22.
  16 things on Sep 22 — your biggest day yet.
  Consistency 1.15× across 16 habits — 23% compounded on
    Weigh in, Boots.dev coding session, Bath.
  💬 You just can't beat the person who never gives up. — Babe Ruth
```

## Proof

```
MUTANT restore derived-first (the reported bug)   2 failed
full suite                                     3308 passed
```
