import { formatMonthDay } from '../../lib/dates';
import { formatAmount } from '../../lib/units';
import type { ExerciseProgression, PrescribedSet } from '../../lib/trainingApi';

interface TargetLineInput {
  set: PrescribedSet;
  /** The load to show, a scaled integer: this session's last logged, else the prescription. */
  load: number;
  loadUnknown: boolean;
  progression?: ExerciseProgression;
}

/** The one line under an exercise's name: `3 × 8-10 @ 135.0 lb`, plus whatever
 * 139's calibration says. Keyed on `status`, never on the date being present:
 * a Session prescribed at 0 outside the window is `calibrating` with no date,
 * and reads "settling your weight". The date is the server's, never computed here. */
export function targetLine({ set, load, loadUnknown, progression }: TargetLineInput): string {
  const shape = `${set.target_sets} × ${set.rep_lo}-${set.rep_hi}`;
  const calibrating = progression?.status === 'calibrating';
  const note = !calibrating
    ? null
    : progression.calibrating_until
      ? `calibrating until ${formatMonthDay(progression.calibrating_until)}`
      : 'settling your weight';

  if (loadUnknown) return note ? `${shape} · ${note}` : `${shape} — pick your weight`;
  const base = `${shape} @ ${formatAmount(load, 'POUNDS')}`;
  return note ? `${base} · ${note}` : base;
}
