import { useReducer, useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import {
  entryReducer,
  initialEntry,
  loadOf,
  repsLabel,
  repsOf,
  sameSet,
  weightLabel,
  type EntrySeed,
} from '../../lib/setEntry';
import type { SetValues } from '../../lib/trainingSetsApi';
import { SetKeypad } from './SetKeypad';
import { SetFieldRow } from './SetFieldRow';
import { EffortPicker } from './EffortPicker';

interface SetSheetBase {
  /** The dialog's accessible name. */
  label: string;
  heading: string;
  subheading: string;
  /** Where the fields start: `ExerciseBlock`'s seeds for a new set, the set's own values for an edit. */
  seed: EntrySeed;
  pending: 'save' | 'remove' | null;
  error: string | null;
  onCancel: () => void;
}

export type SetLogSheetProps = SetSheetBase &
  (
    | {
        kind: 'log';
        /** A finished Session: this is a Backfill (ticket 149), and the sheet says so. */
        backfill?: boolean;
        onConfirm: (values: SetValues) => void;
      }
    | {
        kind: 'edit';
        /** A finished Session: saving re-works the next weights (D5). */
        correction: boolean;
        onSave: (values: SetValues) => void;
        onRemove: () => void;
      }
  );

const BACKFILL_NOTE = "Adding a set you did but didn't log. This can only raise the day.";

const CORRECTION_NOTE =
  'This session is finished. Saving changes the record and re-works your next weights.';

/**
 * The sheet a set chip opens, to log a new set or to edit one (ticket 141).
 *
 * Reps and Weight are both `[−] value [+]`, and one keypad types into
 * whichever is selected, so the iOS keyboard never opens over the sheet. The
 * values stay text until they are sent (`lib/setEntry.ts`).
 *
 * A hold (ticket 155) counts Seconds and asks no effort: it sends `rir: null`.
 * ⚠️ Effort is never seeded. Carrying set 1's answer into set 2 is exactly the
 * dependence the lifter complained about, so it opens with nothing picked.
 * ⚠️ Ticket 112's ramp-in survives: an unknown weight reads "—" and the cue
 * stays until a weight is typed or stepped. A 0 reads "Bodyweight" (ticket 144).
 */
export function SetLogSheet(props: SetLogSheetProps) {
  const { seed, pending, error, onCancel } = props;
  const [entry, dispatch] = useReducer(entryReducer, seed, initialEntry);
  // Armed against one exact entry: any change builds a new object, so
  // "touch anything else" disarms the confirmation with no effect to write.
  const [armedFor, setArmedFor] = useState<typeof entry | null>(null);
  const armed = armedFor === entry;

  const values: SetValues = { reps: repsOf(entry), load: loadOf(entry), rir: entry.rir };
  const busy = pending !== null;
  const unchanged = sameSet(entry, seed);

  return (
    <Sheet open onClose={onCancel} title={props.label}>
      <div className="form-body training-numpad">
        <p className="training-numpad__title">{props.heading}</p>
        <p className="training-numpad__target num">{props.subheading}</p>
        {props.kind === 'edit' && props.correction && (
          <p className="training-numpad__banner" role="note">
            <span className="training-numpad__banner-tag">Correction</span> {CORRECTION_NOTE}
          </p>
        )}

        {props.kind === 'log' && props.backfill && (
          <p className="training-numpad__banner" role="note">
            <span className="training-numpad__banner-tag">Backfill</span> {BACKFILL_NOTE}
          </p>
        )}

        <SetFieldRow
          field="reps"
          name={entry.timed ? 'Seconds' : 'Reps'}
          text={repsLabel(entry)}
          active={entry.active === 'reps'}
          onSelect={() => dispatch({ type: 'select', field: 'reps' })}
          onStep={(direction) => dispatch({ type: 'step', field: 'reps', direction })}
        />
        <SetFieldRow
          field="weight"
          name="Weight"
          text={weightLabel(entry)}
          active={entry.active === 'weight'}
          onSelect={() => dispatch({ type: 'select', field: 'weight' })}
          onStep={(direction) => dispatch({ type: 'step', field: 'weight', direction })}
        />
        {entry.weightUnknown && (
          <p className="training-numpad__load-cue">
            Pick a weight you finish with 2–3 reps left. Enter 0 for bodyweight.
          </p>
        )}

        <SetKeypad
          dotDisabled={entry.active === 'reps'}
          onKey={(key) => dispatch({ type: 'key', key })}
          onBackspace={() => dispatch({ type: 'backspace' })}
        />
        {!entry.timed && (
          <EffortPicker value={entry.rir} onPick={(rir) => dispatch({ type: 'effort', rir })} />
        )}

        {props.kind === 'edit' && (
          <Button
            variant={armed ? 'ghost' : 'quiet'}
            className="training-numpad__remove"
            disabled={busy}
            onClick={() => (armed ? props.onRemove() : setArmedFor(entry))}
          >
            {pending === 'remove' ? 'Removing…' : armed ? 'Tap again to remove' : 'Remove set'}
          </Button>
        )}

        <div className="training-numpad__footer">
          {error && <p className="row-error">{error}</p>}
          <div className="form-actions">
            <Button variant="quiet" onClick={onCancel} disabled={busy}>
              Cancel
            </Button>
            {props.kind === 'log' ? (
              <Button
                variant="primary"
                disabled={busy || values.reps <= 0}
                onClick={() => props.onConfirm(values)}
              >
                {pending === 'save'
                  ? props.backfill ? 'Adding…' : 'Logging…'
                  : props.backfill ? 'Add set' : 'Log set'}
              </Button>
            ) : (
              <Button
                variant="primary"
                disabled={busy || unchanged || values.reps <= 0}
                onClick={() => props.onSave(values)}
              >
                {pending === 'save' ? 'Saving…' : 'Save'}
              </Button>
            )}
          </div>
        </div>
      </div>
    </Sheet>
  );
}
