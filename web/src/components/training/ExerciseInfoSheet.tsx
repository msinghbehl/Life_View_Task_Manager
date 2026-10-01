import { Sheet } from '../ui/Sheet';
import { useExerciseDetail } from '../../hooks/useTraining';

interface ExerciseInfoSheetProps {
  exerciseId: number;
  onClose: () => void;
}

/**
 * The `ⓘ form` affordance (ticket 107's mockup) -- a minimal version on
 * purpose, ticket 111 owns the real one. Shows exactly what
 * `GET /exercises/{id}` already returns: cues, muscles by role, and the
 * first image if the seeded row has one. No video player, no 1RM
 * calculator, nothing this ticket didn't ask for.
 */
export function ExerciseInfoSheet({ exerciseId, onClose }: ExerciseInfoSheetProps) {
  const { data: exercise, isLoading, isError } = useExerciseDetail(exerciseId);

  return (
    <Sheet open onClose={onClose} title={exercise?.name ?? 'Exercise'}>
      <div className="form-body training-info">
        {isLoading && <p className="section-hint">Loading…</p>}
        {isError && <p className="section-hint">Couldn't load this exercise.</p>}
        {exercise && (
          <>
            <h2 className="training-info__name">{exercise.name}</h2>
            <p className="training-info__meta">
              {[exercise.equipment, exercise.mechanic, exercise.level].filter(Boolean).join(' · ')}
            </p>
            {exercise.images.length > 0 && (
              <img
                className="training-info__image"
                src={exercise.images[0]}
                alt={`${exercise.name} demonstration`}
                loading="lazy"
                width={320}
                height={320}
              />
            )}
            {exercise.muscles.length > 0 && (
              <div className="training-info__muscles">
                <p className="subhead">
                  <span>Muscles</span>
                </p>
                <p className="training-info__muscle-list">
                  {exercise.muscles
                    .filter((m) => m.role === 'primary')
                    .map((m) => m.muscle)
                    .join(', ') || '—'}
                  {exercise.muscles.some((m) => m.role === 'secondary') && (
                    <span className="training-info__secondary">
                      {' '}
                      (secondary:{' '}
                      {exercise.muscles
                        .filter((m) => m.role === 'secondary')
                        .map((m) => m.muscle)
                        .join(', ')}
                      )
                    </span>
                  )}
                </p>
              </div>
            )}
            {exercise.cues.length > 0 && (
              <div className="training-info__cues">
                <p className="subhead">
                  <span>Cues</span>
                </p>
                <ul>
                  {exercise.cues.map((cue, i) => (
                    <li key={i}>{cue}</li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </div>
    </Sheet>
  );
}
