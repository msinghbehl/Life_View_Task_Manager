import { ExerciseBlock } from './ExerciseBlock';
import { useFinishSession } from '../../hooks/useTraining';
import type { SessionDetail } from '../../lib/trainingApi';

interface OpenSessionProps {
  programId: number;
  detail: SessionDetail;
  /** Fires once `POST /sessions/{id}/finish` succeeds. `TrainPage` owns
   * what happens next (showing `SessionFinished`) -- see that
   * component's docstring for why this must not be decided locally from
   * a post-finish refetch. */
  onFinished: () => void;
}

/**
 * The open Session itself: one `ExerciseBlock` per frozen
 * `prescribed_set`, never truncated (LVTM-0021 — an unlogged prescribed
 * set is an outstanding obligation), and a sticky footer carrying the
 * running `N of M sets` count and the Finish action.
 */
export function OpenSession({ programId, detail, onFinished }: OpenSessionProps) {
  const finish = useFinishSession(programId);

  return (
    <>
      <ul className="training-exercises">
        {detail.exercises.map((exercise) => (
          <ExerciseBlock
            key={exercise.prescribed_set.id}
            exercise={exercise}
            programId={programId}
            sessionId={detail.session.id}
          />
        ))}
      </ul>
      <footer className="training-footer">
        <span className="training-footer__count num">
          {detail.logged_sets} of {detail.prescribed_sets} sets
        </span>
        <button
          type="button"
          className="training-footer__finish"
          disabled={finish.isPending}
          onClick={() => finish.mutate(detail.session.id, { onSuccess: onFinished })}
        >
          {finish.isPending ? 'Finishing…' : 'Finish'}
        </button>
      </footer>
      {finish.isError && (
        <p className="row-error training-footer__error">Couldn't finish the session — try again.</p>
      )}
    </>
  );
}
