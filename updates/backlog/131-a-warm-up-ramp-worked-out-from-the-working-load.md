# 131 — A warm-up ramp worked out from the working load

Status: needs-spec
Batch: gym ideas from openGym (128–136)
Blocked by: [129 — the load you earned opens your next Session](./129-the-earned-load-opens-the-next-session.md)

Each heavy exercise on `/train` shows the warm-up sets to do before its
working sets, computed from the working load: the bar for 10, then rising
sets, rounded **down** to a weight you can load, never at or above the
working load. A light isolation exercise gets none. Borrowed from
openGym's `warmup-ramp.js`.

Constraints:

- **Display only.** Warm-ups are never logged as sets, so LVTM-0034's
  Completeness, coverage and progression cannot move.
- A fold over the working load and the equipment, recomputed every read.
  Nothing stored.
- Rounding uses 132's loadable weights once that ships; until then, the
  equipment class's increment.
