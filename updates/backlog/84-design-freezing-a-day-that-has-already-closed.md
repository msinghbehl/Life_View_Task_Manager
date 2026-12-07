# 84 — Design: freezing a day that has already closed

Status: needs-decision — **documented only, deliberately not implemented**
Raised by: the user, 2026-09-18, while scoping
[83](../shipped/83-freeze-a-day.md)

> *"Let's not do retroactive freeze for now — you can only freeze today or
> a future day, you cannot freeze any past day for now. Add past day
> freeze as another update for backlog."*

[83](../shipped/83-freeze-a-day.md) ships exactly that: `freeze_day` and
`unfreeze_day` both refuse a day before `today`, with the reason in the
message, and `GET /days/{day}/freeze` carries `can_change` so no client
has to re-derive the rule.

## Why it was excluded, and why it is not merely "more of the same"

A freeze changes what was **owed**. Applied to a day that has already
closed, it:

- erases that day's **Forgone** figure — the user may have already read it
  in Growth's breakdown ([76](../shipped/76-gap-forgone-xp-named-no-cause.md));
- repaints its **heatmap Mark** from `none_met`/`partial` to `paused`;
- can **restore a broken streak**, since a paused period does not break
  one;
- moves the **Level**, if the streak break that day caused a loss.

That is the definition of
[LVTM-0025](../../docs/adr/0025-a-correction-differs-a-backfill-completes.md)'s
**Correction** — *the past was different* — and that ADR is explicit that
a Correction must never be inferred from an act that looks like an
ordinary edit. "Freeze last Tuesday" and "freeze today" are the same
sentence and two different acts; shipping one button for both is exactly
the conflation it forbids.

⚠️ Note 83 refuses **un-freezing** a closed day for the same reason, and
the symmetry is load-bearing: without it, a day could be frozen today and
un-frozen next week, re-introducing the retroactive verdict change
through the back door.

## What a design has to answer

1. **Which act is it?** Almost certainly a Correction, routed through the
   same repair hooks every other one uses (`core.repair_hooks` — the
   `xp_high_water` and coaching-note regeneration paths). ⚠️ A Correction
   **may lower the Level**
   ([LVTM-0027](../../docs/adr/0027-high-water-marks-are-stored-folds-are-not.md)),
   and a retroactive freeze is one of the few acts that can *raise* it —
   worth checking that hook handles the direction it will actually be
   pushed in here.
2. **Does it need a reason?** 83 makes `reason` optional. A retroactive
   one arguably should not be: it is the only record of why a settled
   verdict moved, and the coaching archive re-reads that month.
3. **How far back?** Unbounded means a bad month can always be rewritten,
   which quietly makes every historical figure provisional. A window — 7
   days, or the current month — keeps the past mostly settled while
   covering the real case ("I was ill on Tuesday and forgot to say so").
4. **Where does it live?** Deliberately *not* the `Freeze today` control
   on `Today`. The whole point is that the two acts stay visibly
   separate — `Growth`'s month calendar
   ([67](../shipped/67-ui-month-calendar-leaner-marks-and-validated-food-lookups.md))
   already draws every past day and is the natural home for editing one.
5. **Does the heatmap say it was corrected?** A day showing `paused`
   looks identical whether it was declared off in advance or rewritten
   afterwards. The honest version distinguishes them; the cheap version
   does not, and quietly makes the record unfalsifiable.

## Not blocked on anything

83's storage already supports it — `day_freeze` rows carry their own
`day`, and nothing in the schema enforces the today-or-later rule. The
refusal lives in `core.day_freeze`, on purpose, so lifting it is a
deliberate change to one guarded function rather than a migration.
