import { formatAmount } from '../../lib/units';
import { effortMark } from '../../lib/setEntry';
import type { LoggedSet } from '../../lib/trainingApi';

interface SetChipsProps {
  exerciseName: string;
  /** How many chips: `max(target_sets, live logged sets)`, never truncated (LVTM-0021). */
  count: number;
  logged: LoggedSet[];
  onEdit: (set: LoggedSet, position: number) => void;
  /** Absent on a finished Session: an empty chip there would be a Backfill,
   * which no screen offers, so it renders as a plain non-button. */
  onLog?: (position: number) => void;
}

/** Labelled by position on screen ("set 2" is the second one you see), not by
 * the server's `set_no`, which keeps its gaps after a removal. */
export function SetChips({ exerciseName, count, logged, onEdit, onLog }: SetChipsProps) {
  return (
    <ul className="training-chips" aria-label={`Sets for ${exerciseName}`}>
      {Array.from({ length: count }, (_, i) => {
        const done = logged[i];
        const position = i + 1;
        const mark = done ? effortMark(done.rir) : null;
        return (
          <li key={i}>
            {done ? (
              <button
                type="button"
                className="training-chip training-chip--done num"
                aria-label={`Edit set ${position}: ${done.reps} reps at ${formatAmount(done.load, 'POUNDS')}`}
                onClick={() => onEdit(done, position)}
              >
                <span>{done.reps}</span>
                {mark && <span className="training-chip__effort">{mark}</span>}
              </button>
            ) : onLog ? (
              <button type="button" className="training-chip" onClick={() => onLog(position)}>
                {position}
              </button>
            ) : (
              <span
                className="training-chip training-chip--empty num"
                role="img"
                aria-label={`Set ${position} not logged`}
              >
                {position}
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
