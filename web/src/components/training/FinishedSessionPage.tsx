import '../ui/layout.css';
import '../forms/forms.css';
import './training.css';
import './training-sheets.css';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { EmptyState } from '../ui/EmptyState';
import { formatWeekdayDate } from '../../lib/dates';
import { useExerciseDetail } from '../../hooks/useTraining';
import { addedLater } from '../../lib/addedLater';
import { rangeText } from '../../lib/timedHold';
import { useSessionDetail } from '../../hooks/useSetEdits';
import type { LoggedSet, SessionExerciseDetail, SessionRow } from '../../lib/trainingApi';
import { AddSetSheet } from './AddSetSheet';
import { CardioBlock } from './CardioBlock';
import { EditSetSheet } from './EditSetSheet';
import { SetChips } from './SetChips';
import { SwapExerciseTool } from './SwapExerciseTool';

interface EditingSet {
  set: LoggedSet;
  position: number;
}

function FinishedExercise({
  exercise,
  session,
  finishedAt,
}: {
  exercise: SessionExerciseDetail;
  session: SessionRow;
  finishedAt: string;
}) {
  const sessionId = session.id;
  const { prescribed_set: set, logged_sets: logged } = exercise;
  const { data: detail } = useExerciseDetail(set.exercise_id);
  const name = detail?.name ?? `Exercise ${set.exercise_id}`;
  const [editing, setEditing] = useState<EditingSet | null>(null);
  const [adding, setAdding] = useState<number | null>(null);

  return (
    <li className="training-exercise">
      <div className="training-exercise__head">
        <span className="training-exercise__name">{name}</span>
        <div className="training-exercise__tools">
          <SwapExerciseTool
            sessionId={sessionId}
            programId={session.program_id}
            cardId={session.card_id}
            prescribedSetId={set.id}
            exerciseId={set.exercise_id}
            exerciseName={name}
            logged={logged}
            bodyweight={set.bodyweight}
            timed={set.timed}
            finished
          />
        </div>
      </div>
      <p className="training-exercise__target num">
        {set.target_sets} × {rangeText(set.rep_lo, set.rep_hi, set.timed)}
      </p>
      <SetChips
        exerciseName={name}
        count={Math.max(set.target_sets, logged.length)}
        logged={logged}
        timed={set.timed}
        finishedAt={finishedAt}
        onEdit={(loggedSet, position) => setEditing({ set: loggedSet, position })}
        onAdd={setAdding}
      />
      {adding != null && (
        <AddSetSheet
          sessionId={sessionId}
          prescribedSetId={set.id}
          position={adding}
          exerciseName={name}
          targetSets={set.target_sets}
          repLo={set.rep_lo}
          repHi={set.rep_hi}
          load={set.load}
          bodyweight={set.bodyweight}
          timed={set.timed}
          logged={logged}
          onClose={() => setAdding(null)}
        />
      )}
      {editing && (
        <EditSetSheet
          set={editing.set}
          position={editing.position}
          exerciseName={name}
          repLo={set.rep_lo}
          repHi={set.rep_hi}
          bodyweight={set.bodyweight}
          timed={set.timed}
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
 * ⚠️ Two different acts live here, and each sheet names its own (LVTM-0025).
 * A done chip edits or removes a logged set: a Correction, which can lower the
 * day. An empty chip adds a set you did but didn't log: a Backfill, which can
 * only raise it (ticket 149). A set added after finishing wears a "+".
 */
export function FinishedSessionPage() {
  const navigate = useNavigate();
  const { sessionId } = useParams();
  const id = sessionId ? Number(sessionId) : undefined;
  const { data, isLoading, isError } = useSessionDetail(Number.isInteger(id) ? id : undefined);
  const addedLaterCount = data
    ? data.exercises.reduce(
        (n, e) => n + e.logged_sets.filter((s) => addedLater(s, data.session.finished_at)).length,
        0,
      )
    : 0;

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
              correct it, or tap an empty set to add one you missed. Swap an exercise to say
              you did another one.
              {addedLaterCount > 0 && ' A + marks a set added after finishing.'}
            </p>
            <ul className="training-exercises">
              {data.exercises.map((exercise) => (
                <FinishedExercise
                  key={exercise.prescribed_set.id}
                  exercise={exercise}
                  session={data.session}
                  finishedAt={data.session.finished_at as string}
                />
              ))}
              {data.bouts.map((block) => (
                <CardioBlock key={`bout-${block.prescribed_bout.id}`} block={block} sessionId={data.session.id} finished />
              ))}
            </ul>
          </>
        )}
      </div>
    </main>
  );
}
