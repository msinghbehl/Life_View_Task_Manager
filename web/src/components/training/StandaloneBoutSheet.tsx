import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { emptyFields } from '../../lib/boutEntry';
import { todayIso } from '../../lib/dates';
import { refusalReason } from '../../lib/slotSwapApi';
import { useLogStandaloneBout } from '../../hooks/useCardio';
import { BoutLogSheet } from './BoutLogSheet';
import { ExercisePicker } from './ExercisePicker';

interface Picked {
  id: number;
  name: string;
}

const NONE = new Set<number>();

/**
 * A Bout outside any Session (ticket 176 D5): a Saturday run is not the next
 * Card in the ring (LVTM-0043). Pick a cardio Exercise, then the date (today
 * by default; the server refuses a future one) and the measures. It moves no
 * Habit (175 D8).
 */
export function StandaloneBoutSheet({ onClose }: { onClose: () => void }) {
  const [picked, setPicked] = useState<Picked | null>(null);
  const [query, setQuery] = useState('');
  const [performedOn, setPerformedOn] = useState(todayIso);
  const log = useLogStandaloneBout();

  if (picked == null) {
    return (
      <Sheet open onClose={onClose} title="Log cardio">
        <div className="form-body swap-sheet card-editor-sheet">
          <p className="training-numpad__title">Log cardio</p>
          <ExercisePicker kind="cardio" query={query} onQueryChange={setQuery} hidden={NONE} onPick={setPicked} />
          <div className="form-actions">
            <Button variant="quiet" onClick={onClose}>
              Cancel
            </Button>
          </div>
        </div>
      </Sheet>
    );
  }

  return (
    <BoutLogSheet
      kind="log"
      label={`Log cardio — ${picked.name}`}
      heading="Log cardio"
      subheading={`${picked.name} · not part of a session`}
      seed={emptyFields(2)}
      pending={log.isPending ? 'save' : null}
      error={log.error ? (refusalReason(log.error) ?? "Couldn't log that bout — try again.") : null}
      onCancel={onClose}
      onConfirm={(values) =>
        log.mutate({ exerciseId: picked.id, performedOn, values }, { onSuccess: onClose })
      }
    >
      <div className="field">
        <span className="card-editor-sheet__label">Exercise</span>
        <button
          type="button"
          className="card-editor-sheet__exercise"
          aria-label={`Change exercise (${picked.name})`}
          onClick={() => setPicked(null)}
        >
          <span>{picked.name}</span>
          <span className="card-editor-sheet__change">Change</span>
        </button>
      </div>
      <div className="field">
        <label htmlFor="standalone-date">Date</label>
        <input
          id="standalone-date"
          type="date"
          className="num cardio-standalone__date"
          max={todayIso()}
          value={performedOn}
          onChange={(e) => setPerformedOn(e.target.value)}
        />
      </div>
    </BoutLogSheet>
  );
}
