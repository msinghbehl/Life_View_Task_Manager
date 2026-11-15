import { Link } from 'react-router-dom';
import { Button } from '../ui/Button';
import { formatWeekdayDate } from '../../lib/dates';
import { formatAmount } from '../../lib/units';
import { rangeText } from '../../lib/timedHold';
import { useExerciseDetail } from '../../hooks/useTraining';
import { useLastFinishedSession } from '../../hooks/useSetEdits';
import type { PreviewSlot } from '../../lib/trainingApi';

function PreviewSlotRow({ slot }: { slot: PreviewSlot }) {
  const { data: exercise } = useExerciseDetail(slot.exercise_id);
  // `load === 0` means unknown (ticket 112's ramp-in seed) unless the server
  // says it is bodyweight (ticket 144) -- showing "0.0 lb" would read as a
  // real target before the lifter has ever picked up the exercise.
  const shape = `${slot.target_sets} × ${rangeText(slot.rep_lo, slot.rep_hi, slot.timed)}`;
  const line =
    slot.load !== 0
      ? `${shape} @ ${formatAmount(slot.load, 'POUNDS')}`
      : slot.bodyweight
        ? `${shape} · bodyweight`
        : `${shape} — weight TBD`;
  return (
    <li>
      <span className="row-name">{exercise?.name ?? `Exercise ${slot.exercise_id}`}</span>
      <span className="row-age num">{line}</span>
    </li>
  );
}

interface SessionPreviewProps {
  programId: number;
  cardName: string;
  slots: PreviewSlot[];
  pending: boolean;
  error: boolean;
  onStart: () => void;
}

/**
 * The ring's next Card, rendered as a **preview** before anything is
 * written -- `GET /sessions/today` never opens a Session on its own
 * (`api_routes/training_sessions.py`'s own docstring), so loading this
 * page must never create one either. Only the explicit "Start session"
 * tap does.
 */
export function SessionPreview({
  programId,
  cardName,
  slots,
  pending,
  error,
  onStart,
}: SessionPreviewProps) {
  const { data: last } = useLastFinishedSession(programId);
  return (
    <section className="section" aria-labelledby="train-preview-heading">
      <h2 className="eyebrow" id="train-preview-heading">
        <span>Next up</span>
      </h2>
      <p className="training-preview__card">{cardName}</p>
      <ul className="rows">
        {slots.map((slot) => (
          <PreviewSlotRow key={slot.id} slot={slot} />
        ))}
      </ul>
      {error && <p className="row-error">Couldn't start the session — try again.</p>}
      <Button variant="primary" disabled={pending} onClick={onStart}>
        {pending ? 'Starting…' : 'Start session'}
      </Button>
      {last && (
        <Link className="training-review-link" to={`/train/sessions/${last.id}`}>
          Last session · {formatWeekdayDate(last.occurred_on)}
        </Link>
      )}
    </section>
  );
}
