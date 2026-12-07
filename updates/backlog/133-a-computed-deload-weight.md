# 133 — A computed deload weight

Status: needs-spec — waits on 132 (rounding) and on a real Stall
Batch: gym ideas from openGym (128–136), later

`core.training.progression.deload_candidate` flags a Program but never says
what to lift. openGym deloads to 90% of the held load (`DELOAD_FACTOR
0.9`) after 3 stalls for double progression. Compute the deload load as a
fold, rounded down to a loadable weight (132), and show it where the stall
is shown. Nothing stored; Python computes it, so LVTM-0033 holds.

⚠️ **Restated 2026-11-28 (stale since 147a).** "3 stalls" counted openGym's
stall, and our own old one ("load held twice"). Since
[LVTM-0039](../../docs/adr/0039-a-gain-beats-the-three-week-best.md) a
**Stall** is two consecutive finished Sessions of a Slot with no **Gain**,
and `deload_candidate` reads Gains. The spec must say how many of *those*
Stalls earn a deload, and what "the held load" is when a Slot's last
Sessions differ in weight (the 3-week bar is the natural answer). Trigger:
calibration ends ~2026-11-28; write the spec once a real Stall shows up, and
only after [132](132-plate-math.md) can round the result to a loadable weight.
