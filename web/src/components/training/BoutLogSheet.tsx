import './cardio.css';
import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { parseBout, sameBout, type BoutFields } from '../../lib/boutEntry';
import type { BoutValues } from '../../lib/cardioApi';
import { BoutFieldsEditor } from './BoutFields';

interface BoutSheetBase {
  /** The dialog's accessible name. */
  label: string;
  heading: string;
  subheading: string;
  seed: BoutFields;
  pending: 'save' | 'remove' | null;
  error: string | null;
  onCancel: () => void;
  /** Rendered above the measures: the standalone sheet's exercise and date. */
  children?: React.ReactNode;
}

export type BoutLogSheetProps = BoutSheetBase &
  (
    | { kind: 'log'; backfill?: boolean; onConfirm: (values: BoutValues) => void }
    | { kind: 'edit'; correction: boolean; onSave: (values: BoutValues) => void; onRemove: () => void }
  );

const BACKFILL_NOTE = "Adding a bout you did but didn't log to a finished session.";
const CORRECTION_NOTE = 'This session is finished. Saving changes the record.';

/**
 * Log a Bout, or edit one (ticket 176 D3/D4), the cardio twin of
 * `SetLogSheet`. The Zone opens at the prescribed one and the sheet sends the
 * Zone you pick. Removing asks twice, like a set.
 */
export function BoutLogSheet(props: BoutLogSheetProps) {
  const { seed, pending, error, onCancel } = props;
  const [fields, setFields] = useState(seed);
  const [armed, setArmed] = useState(false);
  const parsed = parseBout(fields);
  const seedValues = parseBout(seed);
  const unchanged = typeof parsed !== 'string' && typeof seedValues !== 'string' && sameBout(parsed, seedValues);
  const busy = pending !== null;
  const edit = (next: BoutFields) => {
    setArmed(false);
    setFields(next);
  };

  return (
    <Sheet open onClose={onCancel} title={props.label}>
      <div className="form-body training-numpad bout-sheet">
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
        {props.children}
        <BoutFieldsEditor fields={fields} onChange={edit} />
        {props.kind === 'edit' && (
          <Button
            variant={armed ? 'ghost' : 'quiet'}
            className="training-numpad__remove"
            disabled={busy}
            onClick={() => (armed ? props.onRemove() : setArmed(true))}
          >
            {pending === 'remove' ? 'Removing…' : armed ? 'Tap again to remove' : 'Remove bout'}
          </Button>
        )}
        <div className="training-numpad__footer">
          {typeof parsed === 'string' && fields !== seed && <p className="row-error">{parsed}</p>}
          {error && <p className="row-error">{error}</p>}
          <div className="form-actions">
            <Button variant="quiet" onClick={onCancel} disabled={busy}>
              Cancel
            </Button>
            {props.kind === 'log' ? (
              <Button
                variant="primary"
                disabled={busy || typeof parsed === 'string'}
                onClick={() => typeof parsed !== 'string' && props.onConfirm(parsed)}
              >
                {pending === 'save'
                  ? props.backfill ? 'Adding…' : 'Logging…'
                  : props.backfill ? 'Add bout' : 'Log bout'}
              </Button>
            ) : (
              <Button
                variant="primary"
                disabled={busy || unchanged || typeof parsed === 'string'}
                onClick={() => typeof parsed !== 'string' && props.onSave(parsed)}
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
