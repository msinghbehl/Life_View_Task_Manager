import { useMemo } from 'react';
import { CardioBlock } from './CardioBlock';
import { ExerciseBlock } from './ExerciseBlock';
import { FinishSession } from './FinishSession';
import { RestTimer } from './RestTimer';
import { useRestTimer } from '../../hooks/useRestTimer';
import { useWakeLock } from '../../hooks/useWakeLock';
import {
  useFinishSession,
  useProgramDetail,
  useSessionProgression,
} from '../../hooks/useTraining';
import type { ExerciseProgression, FinishResponse, SessionDetail } from '../../lib/trainingApi';

interface OpenSessionProps {
  programId: number;
  detail: SessionDetail;
  /** Fires once `POST /sessions/{id}/finish` succeeds. `TrainPage` owns
   * what happens next (showing `SessionFinished`) -- see that
   * component's docstring for why this must not be decided locally from
   * a post-finish refetch. */
  onFinished: (response: FinishResponse) => void;
}

/** `3 of 6 sets`; a cardio-only Session counts its Bouts instead (ticket 177). */
function barCount({ logged_sets, prescribed_sets, bouts }: SessionDetail): string {
  if (prescribed_sets > 0 || bouts.length === 0) return `${logged_sets} of ${prescribed_sets} sets`;
  const done = bouts.filter((block) => block.bouts.length > 0).length;
  return `${done} of ${bouts.length} ${bouts.length === 1 ? 'bout' : 'bouts'}`;
}

/**
 * The open Session itself: one `ExerciseBlock` per frozen
 * `prescribed_set`, never truncated (LVTM-0021 — an unlogged prescribed
 * set is an outstanding obligation). A sticky bar under the header holds
 * the running `N of M sets` count and the rest timer, and nothing that
 * ends anything; Finish closes the list (ticket 148).
 */
export function OpenSession({ programId, detail, onFinished }: OpenSessionProps) {
  const finish = useFinishSession(onFinished);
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
      <div className="training-bar">
        <span className="training-bar__count num">{barCount(detail)}</span>
        <RestTimer
          status={rest.status}
          remainingSeconds={rest.remainingSeconds}
          onExtend={rest.extend}
          onSkip={rest.skip}
        />
      </div>
      <ul className="training-exercises">
        {detail.exercises.map((exercise) => (
          <ExerciseBlock
            key={exercise.prescribed_set.id}
            exercise={exercise}
            programId={programId}
            sessionId={detail.session.id}
            cardId={detail.session.card_id}
            onSetLogged={rest.start}
            progression={progressionByPrescribedSet.get(exercise.prescribed_set.id)}
            slotId={slotIdByCardExercise.get(
              `${detail.session.card_id}:${exercise.prescribed_set.exercise_id}`,
            )}
          />
        ))}
        {detail.bouts.map((block) => (
          <CardioBlock key={`bout-${block.prescribed_bout.id}`} block={block} sessionId={detail.session.id} finished={false} />
        ))}
      </ul>
      <FinishSession
        logged={detail.logged_sets}
        prescribed={detail.prescribed_sets}
        pending={finish.isPending}
        onFinish={() => finish.mutate(detail.session.id)}
      />
      {finish.isError && (
        <p className="row-error training-finish__error">Couldn't finish the session — try again.</p>
      )}
    </>
  );
}
