import './cardio.css';
import { useState } from 'react';
import { Button } from '../ui/Button';
import { boutLine } from '../../lib/boutEntry';
import { formatWeekdayDate } from '../../lib/dates';
import type { StandaloneBout } from '../../lib/cardioApi';
import { useRecentBouts } from '../../hooks/useCardio';
import { EditBoutSheet } from './EditBoutSheet';
import { StandaloneBoutSheet } from './StandaloneBoutSheet';

/**
 * `/train`'s Log cardio entry and its Recent cardio list (ticket 176 D5):
 * secondary, below the Session controls. Each recent Bout opens the same
 * correct / remove sheet a Session's Bout does. A Bout that was a Gain says so
 * on its row: a standalone Bout has no finish receipt (ticket 178 D1).
 */
export function StandaloneCardio() {
  const [logging, setLogging] = useState(false);
  const [editing, setEditing] = useState<StandaloneBout | null>(null);
  const { data: recent, isError } = useRecentBouts();

  return (
    <section className="section cardio-standalone" aria-labelledby="cardio-standalone-heading">
      <h2 className="eyebrow" id="cardio-standalone-heading">
        <span>Recent cardio</span>
        {recent && recent.length > 0 && <span className="n">{recent.length}</span>}
      </h2>
      <Button variant="secondary" onClick={() => setLogging(true)}>
        Log cardio
      </Button>
      {isError && <p className="row-error">Couldn't load recent cardio.</p>}
      {recent && recent.length > 0 && (
        <ul className="cardio-recent" aria-label="Recent cardio">
          {recent.map((bout) => (
            <li key={bout.id}>
              <button
                type="button"
                className="cardio-bout"
                aria-label={`Edit ${bout.exercise_name} bout ${bout.performed_on}`}
                onClick={() => setEditing(bout)}
              >
                <span className="cardio-recent__name">{bout.exercise_name}</span>
                <span className="cardio-recent__line num">
                  {formatWeekdayDate(bout.performed_on)} · {boutLine(bout)}
                </span>
                {bout.gain && <span className="cardio-recent__gain">Gain: your best of the last 3 weeks</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
      {logging && <StandaloneBoutSheet onClose={() => setLogging(false)} />}
      {editing && (
        <EditBoutSheet
          bout={editing}
          exerciseName={editing.exercise_name}
          context={formatWeekdayDate(editing.performed_on)}
          correction={false}
          onClose={() => setEditing(null)}
        />
      )}
    </section>
  );
}
