# 178 — Cardio folds II: Gain, Stall, the cardio Coverage row

Status: ready-for-agent
Batch: cardio, slice 3b of [164](../backlog/164-design-cardio-is-part-of-training.md).
Decisions: [LVTM-0043](../../docs/adr/0043-cardio-is-a-bout-folded-like-a-set.md),
[LVTM-0039](../../docs/adr/0039-a-gain-beats-the-three-week-best.md),
[LVTM-0035](../../docs/adr/0035-the-volume-band-audits-the-program-it-never-generates-it.md).

# Implementation spec

## Decisions

- **D1. Gain: `core/training/cardio_gain.py`.**
  - **The bar** for a Bout `b` is the best live Bout of the same Exercise in
    the `BAR_DAYS` (gain.py's constant) before `b`'s date. Both standalone
    Bouts and Bouts in finished, non-voided Sessions count. "Best" means the
    longest duration, then the greatest distance (none counts as 0), then
    the lowest zone, then the highest id.
  - **`b` is a Gain** when all three hold: `b.zone <= bar.zone`,
    `b.duration_s >= bar.duration_s`, and either `b.duration_s >
    bar.duration_s` or both have a distance and `b.distance_m >
    bar.distance_m`.
  - With no bar, `b` is no Gain. Mirror `gain.is_gain`'s no-bar rule; if it
    differs, follow `gain.py` and note the departure.
  - Cardio Gains appear wherever strength Gains do: the
    finished-Session receipt (`finished_gains` consumers), and the
    standalone Bout's receipt as a one-line note on the Recent cardio row.
- **D2. Stall.** `cardio_stall(conn, cardio_slot_id)` is true when neither of
  the Slot's two most recent finished Sessions has a cardio Gain on its
  exercise, mirroring `progression.stall`. It is reported where strength
  Stall is. ⚠️ **`deload_candidate` never reads it**: there is no load to
  lower. Add a test that a Program with two cardio stalls is not a deload
  candidate.
- **D3. Coverage: the cardio row.** Add it to logged Coverage and to the
  Program audit.
  - **Logged:** the weekly minutes in the window, from live Bouts in
    finished Sessions plus standalone Bouts. Minutes in Zones 4–5 count ×2.
    Keep them as exact Fractions and display them as whole minutes.
  - **Audit:** the planned weekly minutes, `Σ cardio_slot.min_lo × the Card's
    weekly frequency`, with ×2 for Zone ≥ 4. Use the existing
    `_card_weekly_frequency`.
  - **The band** is 150–300, in-process and overridable through a
    `set_cardio_band` / `reset_cardio_band` pair, as muscle bands are. It
    classifies the same way as muscles (`_classify`'s words). The source
    printed beside it is "WHO 2020: 150–300 min moderate a week; vigorous
    counts double".
  - The Coverage UI shows one **Cardio** row in minutes, after the muscles.
- **D4.** Strength Gains, the 2-week Gain standard and the strength
  Checkpoint read strength only, exactly as they do today.

## Tests

- **pytest:**
  - Gain: every clause, the no-bar case, and the distance tie-break.
  - Stall: the cardio stall itself, and that a cardio stall never makes a
    deload candidate.
  - Logged Coverage minutes with the ×2 rule.
  - Audit minutes.
  - The band classes and `set_cardio_band`'s refusals.
- **Properties:** add a cardio Gain to `tests/formal/` that is never true
  without a bar.
- **Playwright:** the Coverage cardio row and a receipt Gain line, with
  visual specs.
- **Journey:** extend `train-cardio.mjs` to log a second, longer Bout and
  assert the Gain line.

**Mutation proofs:**
1. Gain ignores zone.
2. Coverage counts Zone 4–5 ×1.
3. `deload_candidate` reads cardio stall.
4. Logged Coverage counts a Bout in a voided Session.

Gate: `scripts/verify-all` green.

## Out of scope

Change set lines (179); per-Zone bands (refused, LVTM-0043).

## Carried from 177

- Every Zone digit in a receipt or row is in the mono face ("Zone **2**").
  Today the 177 receipt sets it in the text face.
- The Card editor's `/programs/{id}/next` shows a cardio Slot's own range
  while strength Slots show progressed values. Show the progressed range
  (`next_cardio_prescription`) there too.

## Comments

**2026-12-07 — accepted by the orchestrator at `dcfabab`.** Implementer's
`verify-all` PASS 54 steps (`.verify-runs/verify-all-2026-12-07T20-13-52Z.txt`;
pytest 5290 passed / 19 skipped, Playwright 1548, `tests/formal` 15 incl. G1).
An earlier run failed once on `area-page-redesign [iPhone SE dark]` (console
422s from `/areas/abc` firing `area_id=NaN` widget requests, a known
intermittent journey failure that predates this ticket; filed as 180).
Re-verified by hand: mutant "Zone 4–5 counts ×1" (2 red), restored;
`deload_candidate` does not read cardio. Coverage snapshot read.

Departures accepted: logged cardio over 30d is a true weekly figure (×7/30);
`audit_cardio` is its own function, not a key of `audit_program`; cardio stalls
get their own Block Review line, labelled "never a deload reason"; the Zone digit
was already mono (proved by advance width) and every receipt figure now goes
through one `Figures` component; snapshots regenerated as listed; the bar
excludes open Sessions.

**Follow-ups:** the Cardio row's class reads "BELOW MV", muscle-volume jargon
that means nothing for minutes. Say "below 150 min" / "in band" / "above 300
min" (→ 179). The 30d strength `weekly_sets` reads a raw 30-day total beside
cardio's true weekly figure; whether strength should be weekly too is a
strength-fold change, left for the user.
