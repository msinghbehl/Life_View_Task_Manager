# 71 — Design: ingesting a workout log the user keeps elsewhere

Status: ✅ **SHIPPED 2026-10-03** — `e682ff1` `70ba3a3`

> Superseded by 107. Its premise inverted (the app prescribes and the user logs in place) and its "an imported workout earns nothing" constraint was deliberately overturned by LVTM-0034.
>
> Part of the strength-training build; the full commit table and the
> live state are in [TRAINING-BUILD.md](../shipped/TRAINING-BUILD.md).

Original status below.

Status: **RESOLVED 2026-09-27** — superseded by
[107](./107-the-workout-log-and-the-frozen-session.md), which is ready-for-agent.

> ⚠️ **The premise inverted.** This ticket assumed a spreadsheet the user keeps
> elsewhere, ingested by a script. In the 2026-09-27 grilling the user asked for
> the opposite: **the app prescribes and the user logs in place**, editing the
> prescription down to what they actually managed. The CSV import survives only
> as an optional backfill path.
>
> ⚠️ **Its load-bearing constraint was overturned, deliberately.** *"An imported
> workout earns nothing"* is correct for a row typed after the fact and wrong for
> a prescription written in advance and graded against — see
> [LVTM-0034](../../docs/adr/0034-session-completeness-re-prices-the-habits-unit.md),
> which re-prices the Gym Habit's unit by completeness rather than minting new XP.
>
> Its five open questions all answered: **schema** one-row-per-set (107);
> **agent?** no, deterministic import and a deterministic progression fold
> ([LVTM-0033](../../docs/adr/0033-progression-is-a-fold-not-a-coach.md));
> **idempotency** natural key on the dataset slug; **exercise names** a reference
> table seeded from `free-exercise-db`; **CSV or xlsx** moot — logging is in-app.

Original status: needs-decision — documented only, deliberately not implemented
Raised by: the user, 2026-09-12
Wanted from: **a few weeks out**, feeding
[70](./70-design-a-fitness-coach-over-food-weight-and-workouts.md)

> *"I am also thinking about logging my workouts too, a few weeks into
> the app — thinking about maintaining a separate Excel where I log, and
> then an agent can ingest them."*

## What exists today, and what is missing

The system knows **that** you trained — a gym Habit completion, a streak,
a heatmap Mark, XP. It knows nothing about **what** you did: no exercise,
no sets, no reps, no load. So it cannot tell a 20-minute walk from a
heavy squat session, and neither can
[70](./70-design-a-fitness-coach-over-food-weight-and-workouts.md)'s
coach, which is the whole reason this ticket exists.

## The spreadsheet-first instinct is correct, and worth naming

The obvious objection is "there is already a capture bot, why a
spreadsheet?" The answer is that a set log is **tabular, dense and
entered in bulk** — five exercises × four sets is twenty rows of three
numbers, typed at the gym between sets. That is a grid, not a chat
message. Compare what the bot is genuinely good at: one thing, one
sentence, in passing.

⚠️ **But this is the second time the system would depend on a
spreadsheet**, and the first one is the thing this project exists to
replace (Task_IQ's Google Sheet). Worth being explicit that this is a
*different* relationship: the Sheet was Task_IQ's **database**; this is
an **input format** the app ingests and then owns. If the spreadsheet
ever becomes the place workouts *live* and the app is just a viewer,
this ticket has failed.

The precedent to copy already exists and works:

```
python scripts/foods.py import ~/foods.csv
```

A terminal CSV import, **no LLM anywhere in it**, validating as it goes.
Same shape: `scripts/workouts.py import ~/workouts.csv`.

## ⚠️ Does this violate "no importer"?

[LVTM-0016](../../docs/adr/0016-the-new-system-starts-empty.md) says the
system starts empty and **no importer is ever written**. This must be
answered head-on rather than quietly ignored.

**It does not conflict**, and the reason matters. 0016's argument was
never "importing is bad" — it was that *the Sheet had nothing importable*:
`set_status` wrote `Status` alone and `Timestamp` was capture time, so no
completion date existed and therefore **no streak, heatmap or XP was
derivable from it at any price**. The ADR refused to fabricate history
that the source did not contain.

A workout log the user writes deliberately, with real dates, is the
opposite case: the dates are the point. What 0016 still forbids, and what
this ticket must not do, is **letting imported rows manufacture economy
state** — see below.

## ⚠️ The load-bearing constraint: an imported workout earns nothing

[LVTM-0013](../../docs/adr/0013-pre-commitment-earns-every-earn-has-a-forgone-twin.md):
**only pre-commitment earns, and every earn has a forgone twin.** A
workout row typed into a spreadsheet after the fact is not a
pre-commitment — there is no version of it you could have *forgone*,
because the row simply wouldn't have been written. So:

- Imported workouts are **records, not completions**. Zero XP.
- They do **not** create or satisfy Habit completions. The gym Habit is
  already the pre-committed thing and already earns; paying twice for
  one session would be double-counting, and doing it *by import* would
  mean XP could be manufactured by editing a spreadsheet.
- They earn **no heatmap Mark**
  ([LVTM-0022](../../docs/adr/0022-the-heatmap-is-the-economy-drawn.md):
  the heatmap is the economy drawn, so no XP means no Mark — the same
  rule that gives a dateless Task completion no mark).

This makes workouts a genuinely **new kind of thing** in the model: a
detail log attached to a day, read by views and by the coach, touching
no fold. That is a clean place to sit, and it is worth checking it stays
that way — the moment someone wants a "workout streak", it is a **Habit**,
not this table.

## What is undecided

1. **The schema.** One row per *set* (`day, exercise, set_no, reps,
   weight`) is the honest grain and aggregates upward; one row per
   session with a prose blob is easier to write but unqueryable — and
   the only consumer that matters,
   [70](./70-design-a-fitness-coach-over-food-weight-and-workouts.md),
   needs to reason about load over time.
   ⚠️ `weight` is an amount, so
   [LVTM-0007](../../docs/adr/0007-amounts-are-scaled-integers.md)
   applies: 22.5 lb is `225`, never a float.
2. **Does it need an agent at all?** The user said "an agent can ingest
   them", but if the spreadsheet has fixed columns, parsing is
   deterministic and an LLM adds a failure mode for nothing — `foods.py
   import` proves the point. An LLM earns its place only if the log is
   free-text (*"bench 3x8 @135, felt easy"*), which is a real
   possibility worth asking about **before** choosing the schema, since
   it decides the answer.
3. **Idempotency.** Re-importing the same file must not duplicate rows —
   the "did I already import Tuesday?" problem. Needs a natural key or
   an explicit per-day replace. This is the single most likely source of
   silent corruption in the whole feature.
4. **Exercise names.** Free text drifts (`Bench`/`bench press`/`BP`) and
   becomes unqueryable within weeks. A reference table like `food` is
   the proven answer here, including its ambiguity guard (ticket 61).
5. **CSV or `.xlsx`?** The user said Excel. CSV needs no dependency;
   `.xlsx` means adding `openpyxl` against the "keep dependencies
   minimal" convention. Exporting one sheet to CSV is a two-click
   habit — probably worth the ask.
