import '../ui/layout.css';
import '../forms/forms.css';
import './training.css';
import './training-sheets.css';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { EmptyState } from '../ui/EmptyState';
import { formatWeekdayDate } from '../../lib/dates';
import { useExerciseDetail } from '../../hooks/useTraining';
import { useSessionDetail } from '../../hooks/useSetEdits';
import type { LoggedSet, SessionExerciseDetail } from '../../lib/trainingApi';
import { EditSetSheet } from './EditSetSheet';
import { SetChips } from './SetChips';

interface EditingSet {
  set: LoggedSet;
  position: number;
}

function FinishedExercise({ exercise }: { exercise: SessionExerciseDetail }) {
  const { prescribed_set: set, logged_sets: logged } = exercise;
  const { data: detail } = useExerciseDetail(set.exercise_id);
  const name = detail?.name ?? `Exercise ${set.exercise_id}`;
  const [editing, setEditing] = useState<EditingSet | null>(null);

  return (
    <li className="training-exercise">
      <div className="training-exercise__head">
        <span className="training-exercise__name">{name}</span>
      </div>
      <p className="training-exercise__target num">
        {set.target_sets} × {set.rep_lo}-{set.rep_hi}
      </p>
      <SetChips
        exerciseName={name}
        count={Math.max(set.target_sets, logged.length)}
        logged={logged}
        onEdit={(loggedSet, position) => setEditing({ set: loggedSet, position })}
      />
      {editing && (
        <EditSetSheet
          set={editing.set}
          position={editing.position}
          exerciseName={name}
          repLo={set.rep_lo}
          repHi={set.rep_hi}
          bodyweight={set.bodyweight}
          correction
          onClose={() => setEditing(null)}
        />
      )}
    </li>
  );
}

/**
 * `/train/sessions/:sessionId` -- a finished Session, read back and
 * correctable (ticket 141 D5). Outside `ShellLayout`, like `/train`.
 *
 * ⚠️ Only a done chip is a button. An empty chip here would log a NEW set
 * into a closed Session, which is a Backfill, and nothing offers that
 * (LVTM-0025). Editing or removing a logged set is a Correction, and the
 * sheet says so.
 */
export function FinishedSessionPage() {
  const navigate = useNavigate();
  const { sessionId } = useParams();
  const id = sessionId ? Number(sessionId) : undefined;
  const { data, isLoading, isError } = useSessionDetail(Number.isInteger(id) ? id : undefined);

  return (
    <main className="page standalone-page" data-testid="finished-session-page">
      <header className="header">
        <button type="button" className="header__back" onClick={() => navigate(-1)} aria-label="Back">
          ‹
        </button>
        <h1>Finished session</h1>
      </header>
      <div className="page__scroll">
        {isLoading ? (
          <p className="section-hint">Loading…</p>
        ) : isError || !data ? (
          <EmptyState
            kind="empty-and-broken"
            level="h2"
            title="Couldn't load this"
            body="That session couldn't be fetched."
          />
        ) : data.session.finished_at == null ? (
          <p className="section-hint">
            This session isn't finished yet. <Link to="/train">Back to Train</Link>
          </p>
        ) : (
          <>
            <p className="section-hint training-finished__hint">
              <span className="num">{formatWeekdayDate(data.session.occurred_on)}</span> · tap a set to
              correct it.
            </p>
            <ul className="training-exercises">
              {data.exercises.map((exercise) => (
                <FinishedExercise key={exercise.prescribed_set.id} exercise={exercise} />
              ))}
            </ul>
          </>
        )}
      </div>
    </main>
  );
}
