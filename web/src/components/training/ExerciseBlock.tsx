import { useState } from 'react';
import { formatAmount } from '../../lib/units';
import { useExerciseDetail, useLogSet, useSetRir } from '../../hooks/useTraining';
import type { SessionExerciseDetail } from '../../lib/trainingApi';
import { SetLogSheet } from './SetLogSheet';
import { ExerciseInfoSheet } from './ExerciseInfoSheet';

interface ExerciseBlockProps {
  exercise: SessionExerciseDetail;
  programId: number;
  sessionId: number;
}

/** 0 = failed, 1 = 1-2 left, 3 = 3+ left (LVTM-0032/`core.session_log`).
 * ⚠️ Every value here is a literal `number`, never `true`/`false` -- see
 * `trainingApi.ts`'s module docstring for why that distinction is
 * load-bearing on this exact field. */
const RIR_OPTIONS: { value: 0 | 1 | 3; label: string }[] = [
  { value: 0, label: 'Failed' },
  { value: 1, label: '1-2 left' },
  { value: 3, label: '3+ left' },
];

/**
 * One frozen `prescribed_set` block (ticket 107's `/train` mockup): the
 * target line, tappable set chips, the per-exercise RIR row, and the
 * `ⓘ form` / `⊘ not available here` pair.
 *
 * ⚠️ Chips never truncate (LVTM-0021): the count rendered is
 * `max(target_sets, live logged sets)`, so a lifter who logs a sixth set
 * against a 5-set target still sees every one of them, not `+1 more`.
 */
export function ExerciseBlock({ exercise, programId, sessionId }: ExerciseBlockProps) {
  const { prescribed_set: set, logged_sets: logged, rir } = exercise;
  const { data: exerciseDetail } = useExerciseDetail(set.exercise_id);
  const name = exerciseDetail?.name ?? `Exercise ${set.exercise_id}`;

  const logSet = useLogSet(programId, sessionId);
  const setRir = useSetRir(programId, sessionId);

  const [loggingSetNo, setLoggingSetNo] = useState<number | null>(null);
  const [infoOpen, setInfoOpen] = useState(false);

  const chipCount = Math.max(set.target_sets, logged.length);
  const complete = logged.length >= set.target_sets;

  return (
    <li className="training-exercise" data-complete={complete ? 'yes' : undefined}>
      <div className="training-exercise__head">
        <span className="training-exercise__name">{name}</span>
        <div className="training-exercise__tools">
          <button
            type="button"
            className="training-exercise__tool"
            aria-label={`Form cues for ${name}`}
            onClick={() => setInfoOpen(true)}
          >
            ⓘ
          </button>
          {/* ⊘ not available here -- ticket 112 wires the gym-equipment
              inventory. Visibly inert rather than faked: disabled, with a
              title naming why, never a tap that silently does nothing. */}
          <button
            type="button"
            className="training-exercise__tool"
            disabled
            aria-disabled="true"
            aria-label={`Equipment availability for ${name} isn't wired up yet`}
            title="Equipment availability isn't wired up yet (ticket 112)"
          >
            ⊘
          </button>
        </div>
      </div>
      <p className="training-exercise__target num">
        {set.target_sets} × {set.rep_lo}-{set.rep_hi} @ {formatAmount(set.load, 'POUNDS')}
      </p>

      <ul className="training-chips" aria-label={`Sets for ${name}`}>
        {Array.from({ length: chipCount }, (_, i) => {
          const done = logged[i];
          return (
            <li key={i}>
              {done ? (
                <span className="training-chip training-chip--done num" title={`${done.reps} reps`}>
                  {done.reps}
                </span>
              ) : (
                <button
                  type="button"
                  className="training-chip"
                  onClick={() => {
                    logSet.reset();
                    setLoggingSetNo(i + 1);
                  }}
                >
                  {i + 1}
                </button>
              )}
            </li>
          );
        })}
      </ul>

      <div className="training-rir" role="group" aria-label={`How did ${name} feel`}>
        {RIR_OPTIONS.map((opt) => (
          <button
            type="button"
            key={opt.value}
            className="training-rir__btn"
            aria-pressed={rir === opt.value}
            disabled={setRir.isPending}
            onClick={() => setRir.mutate({ prescribedSetId: set.id, rir: opt.value })}
          >
            {opt.label}
          </button>
        ))}
      </div>
      {setRir.isError && <p className="row-error">Couldn't save that — try again.</p>}

      {loggingSetNo != null && (
        <SetLogSheet
          exerciseName={name}
          setNumber={loggingSetNo}
          targetSets={set.target_sets}
          repLo={set.rep_lo}
          repHi={set.rep_hi}
          prescribedLoad={set.load}
          pending={logSet.isPending}
          error={logSet.isError}
          onCancel={() => {
            logSet.reset();
            setLoggingSetNo(null);
          }}
          onConfirm={(reps, load) =>
            logSet.mutate(
              { prescribedSetId: set.id, reps, load },
              { onSuccess: () => setLoggingSetNo(null) },
            )
          }
        />
      )}
      {infoOpen && <ExerciseInfoSheet exerciseId={set.exercise_id} onClose={() => setInfoOpen(false)} />}
    </li>
  );
}
