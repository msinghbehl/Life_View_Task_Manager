import { formatAmount } from '../../lib/units';
import { addedLater } from '../../lib/addedLater';
import { effortMark } from '../../lib/setEntry';
import { countText, countWords } from '../../lib/timedHold';
import type { LoggedSet } from '../../lib/trainingApi';

interface SetChipsProps {
  exerciseName: string;
  /** How many chips: `max(target_sets, live logged sets)`, never truncated (LVTM-0021). */
  count: number;
  logged: LoggedSet[];
  /** A hold (ticket 155): a done chip reads seconds, `43 s` or `1:05`. */
  timed: boolean;
  onEdit: (set: LoggedSet, position: number) => void;
  /** An open Session: an empty chip logs a set. */
  onLog?: (position: number) => void;
  /** A finished Session: an empty chip adds a set you did but didn't log, a
   * Backfill (ticket 149). With neither prop an empty chip is not a button. */
  onAdd?: (position: number) => void;
  /** The Session's `finished_at`; a set stamped after it is marked "added later". */
  finishedAt?: string | null;
}

/** Labelled by position on screen ("set 2" is the second one you see), not by
 * the server's `set_no`, which keeps its gaps after a removal. */
export function SetChips({ exerciseName, count, logged, timed, onEdit, onLog, onAdd, finishedAt }: SetChipsProps) {
  return (
    <ul className="training-chips" aria-label={`Sets for ${exerciseName}`}>
      {Array.from({ length: count }, (_, i) => {
        const done = logged[i];
        const position = i + 1;
        const mark = done ? effortMark(done.rir) : null;
        const later = done ? addedLater(done, finishedAt) : false;
        return (
          <li key={i}>
            {done ? (
              <button
                type="button"
                className={`training-chip training-chip--done num${timed ? ' training-chip--hold' : ''}`}
                aria-label={`Edit set ${position}: ${countWords(done.reps, timed)} at ${formatAmount(done.load, 'POUNDS')}${later ? ', added later' : ''}`}
                onClick={() => onEdit(done, position)}
              >
                <span>{countText(done.reps, timed)}</span>
                {mark && <span className="training-chip__effort">{mark}</span>}
                {later && (
                  <span className="training-chip__later" aria-hidden="true">
                    +
                  </span>
                )}
              </button>
            ) : onLog ? (
              <button type="button" className="training-chip" onClick={() => onLog(position)}>
                {position}
              </button>
            ) : onAdd ? (
              <button
                type="button"
                className="training-chip training-chip--add num"
                aria-label={`Add set ${position}`}
                onClick={() => onAdd(position)}
              >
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
