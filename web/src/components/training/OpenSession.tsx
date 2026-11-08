import { useMemo } from 'react';
import { ExerciseBlock } from './ExerciseBlock';
import { RestTimer } from './RestTimer';
import { useRestTimer } from '../../hooks/useRestTimer';
import { useWakeLock } from '../../hooks/useWakeLock';
import {
  useFinishSession,
  useProgramDetail,
  useSessionProgression,
} from '../../hooks/useTraining';
import type { ExerciseProgression, SessionDetail } from '../../lib/trainingApi';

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
  const finish = useFinishSession();
  const { data: progression } = useSessionProgression(detail.session.id);
  const { data: programDetail } = useProgramDetail(programId);

  // Keyed by `prescribed_set_id` -- `session_progression` (core/training/
  // progression.py) already keys its own per-exercise results that way, and every
  // `ExerciseBlock` already has its own `prescribed_set.id` in hand.
  const progressionByPrescribedSet = useMemo(() => {
    const map = new Map<number, ExerciseProgression>();
    for (const row of progression?.exercises ?? []) map.set(row.prescribed_set_id, row);
    return map;
  }, [progression]);

  // Resolves a live Slot's own id for `(card_id, exercise_id)` -- the one
  // thing `prescribed_set` never carries (`core/training/progression.py`'s own
  // docstring), needed to `PATCH /slots/{slot_id}` from the
  // `needs_increment` prompt.
  const slotIdByCardExercise = useMemo(() => {
    const map = new Map<string, number>();
    for (const card of programDetail?.cards ?? []) {
      for (const slot of card.slots) map.set(`${card.id}:${slot.exercise_id}`, slot.id);
    }
    return map;
  }, [programDetail]);

  const rest = useRestTimer(detail.session.id);
  useWakeLock();

  return (
    <>
      <ul className="training-exercises">
        {detail.exercises.map((exercise) => (
          <ExerciseBlock
            key={exercise.prescribed_set.id}
            exercise={exercise}
            programId={programId}
            sessionId={detail.session.id}
            onSetLogged={rest.start}
            progression={progressionByPrescribedSet.get(exercise.prescribed_set.id)}
            slotId={slotIdByCardExercise.get(
              `${detail.session.card_id}:${exercise.prescribed_set.exercise_id}`,
            )}
          />
        ))}
      </ul>
      <footer className="training-footer">
        <span className="training-footer__count num">
          {detail.logged_sets} of {detail.prescribed_sets} sets
        </span>
        <RestTimer
          status={rest.status}
          remainingSeconds={rest.remainingSeconds}
          onExtend={rest.extend}
          onSkip={rest.skip}
        />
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
