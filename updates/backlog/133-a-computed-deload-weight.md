# 133 — A computed deload weight

Status: needs-spec
Batch: gym ideas from openGym (128–136), later

`core.training.progression.deload_candidate` flags a Program but never says
what to lift. openGym deloads to 90% of the held load (`DELOAD_FACTOR
0.9`) after 3 stalls for double progression. Compute the deload load as a
fold, rounded down to a loadable weight (132), and show it where the stall
is shown. Nothing stored; Python computes it, so LVTM-0033 holds.
