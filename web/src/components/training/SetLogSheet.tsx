import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { formatAmount } from '../../lib/units';

interface SetLogSheetProps {
  exerciseName: string;
  setNumber: number;
  targetSets: number;
  repLo: number;
  repHi: number;
  /** The frozen prescription's load, a scaled integer (LVTM-0007). Seeds
   * the stepper below so an unadjusted confirm logs exactly what the
   * Session asked for. */
  prescribedLoad: number;
  pending: boolean;
  error: boolean;
  onCancel: () => void;
  onConfirm: (reps: number, load: number) => void;
}

const DIGIT_ROWS = [
  ['7', '8', '9'],
  ['4', '5', '6'],
  ['1', '2', '3'],
];

/** 2.5 lb, in the scaled-integer units `load` is always stored in. */
const LOAD_STEP = 25;

/**
 * The number pad a set chip opens (ticket 107's mockup), "seeded with
 * `rep_hi` so the common case is one tap": the reps buffer already reads
 * `rep_hi` the moment this opens, so confirming without touching the
 * keypad at all logs exactly what the Card prescribed. Load defaults to
 * the frozen `load` and only needs the +/- stepper for the rep where it
 * actually changed.
 */
export function SetLogSheet({
  exerciseName,
  setNumber,
  targetSets,
  repLo,
  repHi,
  prescribedLoad,
  pending,
  error,
  onCancel,
  onConfirm,
}: SetLogSheetProps) {
  const [repsText, setRepsText] = useState(String(repHi));
  const [load, setLoad] = useState(prescribedLoad);

  const pressDigit = (d: string) =>
    setRepsText((prev) => {
      const next = prev === '0' ? d : prev + d;
      return next.length > 3 ? prev : next;
    });
  const backspace = () => setRepsText((prev) => (prev.length <= 1 ? '0' : prev.slice(0, -1)));
  const reps = Number.parseInt(repsText, 10) || 0;

  return (
    <Sheet open onClose={onCancel} title={`Log a set — ${exerciseName}`}>
      <div className="form-body training-numpad">
        <p className="training-numpad__title">{exerciseName}</p>
        <p className="training-numpad__target num">
          Set {setNumber} of {targetSets} · target {repLo}–{repHi}
        </p>

        <div className="training-numpad__reps">
          <span className="training-numpad__reps-value num">{repsText}</span>
          <span className="training-numpad__reps-label">reps</span>
        </div>

        <div className="training-numpad__grid">
          {DIGIT_ROWS.map((row) => (
            <div className="training-numpad__row" key={row.join()}>
              {row.map((d) => (
                <button
                  type="button"
                  key={d}
                  className="training-numpad__key num"
                  onClick={() => pressDigit(d)}
                >
                  {d}
                </button>
              ))}
            </div>
          ))}
          <div className="training-numpad__row">
            <button type="button" className="training-numpad__key" onClick={() => setRepsText('0')}>
              C
            </button>
            <button
              type="button"
              className="training-numpad__key num"
              onClick={() => pressDigit('0')}
            >
              0
            </button>
            <button
              type="button"
              className="training-numpad__key"
              aria-label="Backspace"
              onClick={backspace}
            >
              ⌫
            </button>
          </div>
        </div>

        <div className="training-numpad__load">
          <span className="training-numpad__load-label">Load</span>
          <button
            type="button"
            className="training-numpad__step"
            aria-label="Decrease load by 2.5"
            onClick={() => setLoad((l) => Math.max(0, l - LOAD_STEP))}
          >
            −
          </button>
          <span className="training-numpad__load-value num">{formatAmount(load, 'POUNDS')}</span>
          <button
            type="button"
            className="training-numpad__step"
            aria-label="Increase load by 2.5"
            onClick={() => setLoad((l) => l + LOAD_STEP)}
          >
            +
          </button>
        </div>

        {error && <p className="row-error">Couldn't save that set — try again.</p>}

        <div className="form-actions">
          <Button variant="quiet" onClick={onCancel} disabled={pending}>
            Cancel
          </Button>
          <Button variant="primary" disabled={pending || reps <= 0} onClick={() => onConfirm(reps, load)}>
            {pending ? 'Logging…' : 'Log set'}
          </Button>
        </div>
      </div>
    </Sheet>
  );
}
