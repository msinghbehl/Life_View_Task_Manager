import { formatMonthDay } from '../../lib/dates';
import { formatAmount } from '../../lib/units';
import { rangeText } from '../../lib/timedHold';
import type { ExerciseProgression, PrescribedSet, PreviewSlot } from '../../lib/trainingApi';

interface TargetLineInput {
  set: PrescribedSet;
  /** The load to show, a scaled integer: this session's last logged, else the prescription. */
  load: number;
  loadUnknown: boolean;
  /** Ticket 144: the server says load 0 is bodyweight, and `loadUnknown` is then false. */
  bodyweight: boolean;
  progression?: ExerciseProgression;
}

/** The one line under an exercise's name: `3 × 8-10 @ 135.0 lb`, or
 * `3 × 10-15 · bodyweight`, `2 × 30-60 s` for a hold (ticket 155), plus whatever 139's calibration says. Keyed on `status`, never on the date being present:
 * a Session prescribed at 0 outside the window is `calibrating` with no date,
 * and reads "settling your weight". The date is the server's, never computed here. */
export function targetLine({ set, load, loadUnknown, bodyweight, progression }: TargetLineInput): string {
  const shape = `${set.target_sets} × ${rangeText(set.rep_lo, set.rep_hi, set.timed)}`;
  // Nothing to settle at bodyweight: calibration only ever settles a weight.
  const calibrating = progression?.status === 'calibrating' && !(bodyweight && load === 0);
  const note = !calibrating
    ? null
    : progression.calibrating_until
      ? `calibrating until ${formatMonthDay(progression.calibrating_until)}`
      : 'settling your weight';

  if (loadUnknown) return note ? `${shape} · ${note}` : `${shape} — pick your weight`;
  const base = bodyweight
    ? load === 0
      ? `${shape} · bodyweight`
      : `${shape} @ BW + ${formatAmount(load, 'POUNDS')}`
    : `${shape} @ ${formatAmount(load, 'POUNDS')}`;
  return note ? `${base} · ${note}` : base;
}

/** A Slot before its Session opens, as two phrases that each stay whole:
 * `3 × 8-10` and `@ 135.0 lb`, `· bodyweight`, or `— weight TBD` while load 0
 * is unknown (ticket 112's ramp-in). `at` words the weight: the preview's
 * `@`, the Card editor's `· opens at` (153). */
export function previewParts(slot: PreviewSlot, at = '@'): [string, string] {
  const shape = `${slot.target_sets} × ${rangeText(slot.rep_lo, slot.rep_hi, slot.timed)}`;
  if (slot.load !== 0) return [shape, `${at} ${formatAmount(slot.load, 'POUNDS')}`];
  return [shape, slot.bodyweight ? '· bodyweight' : '— weight TBD'];
}

export const previewLine = (slot: PreviewSlot, at = '@'): string => previewParts(slot, at).join(' ');
