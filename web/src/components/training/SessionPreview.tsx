import { Link } from 'react-router-dom';
import { Button } from '../ui/Button';
import { formatWeekdayDate } from '../../lib/dates';
import { useExerciseDetail } from '../../hooks/useTraining';
import { useLastFinishedSession } from '../../hooks/useSetEdits';
import type { PreviewSlot } from '../../lib/trainingApi';
import type { CardioSlot } from '../../lib/cardioApi';
import { prescriptionLine } from '../../lib/boutEntry';
import { previewLine } from './targetLine';

function PreviewSlotRow({ slot }: { slot: PreviewSlot }) {
  const { data: exercise } = useExerciseDetail(slot.exercise_id);
  // Load 0 is unknown unless the server says bodyweight: never "0.0 lb".
  const line = previewLine(slot);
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
  /** Listed after the strength Slots, in D3's wording (176 D6). */
  cardioSlots: CardioSlot[];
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
  cardioSlots,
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
        {cardioSlots.map((slot) => (
          <li key={`cardio-${slot.id}`}>
            <span className="row-name">{slot.exercise_name}</span>
            <span className="row-age num">{prescriptionLine(slot)}</span>
          </li>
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
