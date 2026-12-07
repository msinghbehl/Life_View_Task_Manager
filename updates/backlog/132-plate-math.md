# 132 — Plate math: what to put on the bar

Status: deferred — nothing to compute yet
Batch: gym ideas from openGym (128–136)

A barbell set on `/train` shows the plates per side (`45 + 10 + 2.5`) for
its load, worked out from the plates you own and the bar's weight.
Borrowed from openGym's `plates.js`.

Constraints:

- The plates you own and the bar weight are **configuration**, set on the
  web (LVTM-0009), alongside the equipment inventory from 112a. Amounts
  are scaled integers (LVTM-0007): a 2.5 lb plate is `25`.
- The breakdown is a fold, never stored. A load the plates can't make says
  so ("can't make 137.5 lb with your plates"), never rounds silently.
- 131's warm-up rounding should read the same loadable-weights function.

## Comments

**Deferred 2026-11-07.** The live Program (Full Body A/B/C, 27 Slots) has
no barbell or EZ-bar exercise, and `equipment_inventory` has `barbell`
and `e-z curl bar` off. Plate math would render on zero Slots. Pick this
up when a barbell exercise enters the Program. A barbell Slot in
`/train` is the trigger.

What the Program does need, for comparison: 12 machine and 7 cable Slots
resolve to `needs_increment` until each gets a `slot.increment`. The
existing prompt handles that one Slot at a time. openGym's "machines can
carry their real weight stack" is the closer idea if that prompt proves
tedious.
