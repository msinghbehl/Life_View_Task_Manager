# LVTM-0033 — Progression is a fold, not a coach

Decided 2026-09-27 in
[108 — Double progression, computed](../../updates/backlog/108-double-progression-computed.md).
The user's request named the bot — *"our bot should take notice of this and
build the next version of bicep curl"* — and this ADR records why the bot does
not, and what it does instead.

**Every number you lift under is computed in Python from the set log, by a rule
you can read. The LLM never sets a weight, a rep target or a set count. It
writes prose at a block boundary and nothing else.**

```
next(exercise)  =  fold over that exercise's logged sets

  all prescribed sets at rep_hi and RIR >= 3 -> load + 2 increments, reps to rep_lo
  all prescribed sets at rep_hi and RIR 0-2  -> load + 1 increment,  reps to rep_lo
  any set below rep_hi                       ->  HOLD load, same target
  fewer sets than prescribed                 ->  HOLD load, same target
  held twice, and >1 exercise held         ->  flag STALLED  (deload candidate)

increment = smallest real jump for that slot's equipment class
            (barbell 5 lb, dumbbell 5 lb/hand, machine 1 pin), overridable
```

## Why the LLM was refused this job

There are three LLM call sites today — the classifier (per message), the
nutrition lookup (per unknown food) and the monthly coaching note (one call a
month) — and exactly one stored LLM artifact, `core/coaching_note.py`, whose
docstring states the rule this decision turns on:

> *⚠️ This is deliberately the only stored-because-it-cannot-be-re-derived
> artifact in the whole economy.*

Prose earns that exemption because prose genuinely cannot be re-derived. **A
weight can.** Handing the number to a model would make the most consequential
output in the feature — the one acted on with a loaded barbell — the only
unfalsifiable one, and it would be stored, non-reproducible and unexplainable
in a codebase whose central discipline
([LVTM-0006](./0006-nothing-derived-is-stored.md)) is that derived values are
re-folded on every read so they can never drift from the log that justifies
them.

Double progression is also simply not a judgement call. *"Add 1–2 reps per week
on main compounds, or add load when you hit the top of the range"* is the
standard evidence-based rule, and the RIR term comes from the same place: most
sets at **2–3 RIR** is the sustainable band, and training at 1–3 RIR produces
hypertrophy comparable to training to failure at lower fatigue cost. A rule with
published parameters does not need a model to guess it.

## What the LLM does keep

At the end of a block — not on a fixed 3-week timer, because a block is
conventionally 4–6 weeks and surveyed lifters
[deload every 5.6 ± 2.3 weeks](https://pubmed.ncbi.nlm.nih.gov/38499934/), so a
fixed interval drifts out of phase with the thing it is reviewing — the coach
reads the same log the fold reads and produces two things:

1. **Prose**, into `coaching_note` under a new `period_key` namespace
   (`fitness-<block_id>`), archived in `Growth` beside the monthly note. It is a
   fact, so [LVTM-0015](./0015-a-push-is-a-question.md) forbids pushing it.
2. **A proposed next Program**, as a whole-block diff behind a ✅ gate. Never a
   mid-block edit, never a prompt box, never a number inside an open Session.

⚠️ The gate is [LVTM-0029](./0029-the-bot-may-create-a-commitment-behind-a-confirmation-gate.md)'s
shape but **not** its exemption. 0029's test — *can the whole config be stated in
one sentence?* — a Program fails outright, and
[LVTM-0009](./0009-bot-records-events-web-configures.md) therefore applies in
full: the write lands in a **form**, with the entire proposed Program on one
screen, editable slot-by-slot before anything persists. What makes this legal
where 0029's editing carve-out was refused is LVTM-0032: a Program carries no
versioned history to retroactively touch, because each Session froze its own.

## Consequence: the progression suggestion is not advice

Ticket 70 asked whether the coach gives *advice* or *observation*, and worried
correctly that *"eat 200 more calories"* is a recommendation about the user's
body from a model that knows nothing about their health. This ADR makes the
question disappear for the only output that recommends an action: `@ 45 next
time` is not the system's opinion, it is **the user's own configured rule played
back over their own log**, and the UI must say which logged sets produced it.
Prose stays observational; the number stays mechanical; neither is a model's
view on the user's body.

## Amended 2026-11-07 (ticket 128)

A Session with fewer live logged sets than prescribed now HOLDs. Before this,
the rule only looked at the sets that were logged: a Session that fell apart
after one set (3 prescribed, 1 logged at rep_hi) read as "every set hit
rep_hi" and earned a load jump. A Session that fell apart must never advance
load, so the rule reads the prescription's own `target_sets` (the frozen value
on `prescribed_set`, LVTM-0032) and HOLDs when fewer live sets were logged.
Extra sets beyond the prescription change nothing. This matches LVTM-0034's
`Completeness`, which already denominates a Session by its prescribed sets.
Two incomplete Sessions in a row are a stall, as for any other hold.
