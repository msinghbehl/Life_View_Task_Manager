import { useState } from 'react';
import { Sheet } from '../ui/Sheet';
import { Button } from '../ui/Button';
import { useExerciseDetail } from '../../hooks/useTraining';
import { exerciseImageUrl } from '../../lib/trainingApi';

interface ExerciseInfoSheetProps {
  exerciseId: number;
  onClose: () => void;
}

const FRAME_LABELS = ['Starting position', 'Ending position'];

interface ExerciseFrameProps {
  path: string;
  label: string;
  exerciseName: string;
}

/**
 * One frame of the two-position diagram. Images are served from the
 * upstream raw host, not vendored and not in the offline cache (ticket
 * 21 sized that at `Today` plus shell chrome) -- a network failure here
 * is routine, not a bug, so a failed load swaps to the same neutral
 * `⊘` treatment the rest of the app uses for "unreachable," never a
 * broken-image icon or a thrown error.
 */
function ExerciseFrame({ path, label, exerciseName }: ExerciseFrameProps) {
  const [unreachable, setUnreachable] = useState(false);

  return (
    <figure className="training-info__frame">
      {unreachable ? (
        <div className="training-info__frame-unreachable" role="img" aria-label={`${label} image unreachable`}>
          <span aria-hidden="true">⊘</span>
        </div>
      ) : (
        <img
          className="training-info__frame-img"
          src={exerciseImageUrl(path)}
          alt={`${exerciseName} — ${label.toLowerCase()}`}
          width={160}
          height={160}
          loading="lazy"
          onError={() => setUnreachable(true)}
        />
      )}
      <figcaption className="training-info__frame-caption">{label}</figcaption>
    </figure>
  );
}

/**
 * The `ⓘ form` Sheet (ticket 111): cues as an ordered list, the start/end
 * frame pair, the mechanical facts, and an optional link out to a
 * trusted demo video. Everything here is the seeded Exercise row,
 * rendered as plain text -- never HTML, never an LLM paraphrase. A
 * missing field (30 of 876 rows have no `force`; some have no
 * `instructions` or `images` at all) omits its own row or section
 * rather than printing an empty label.
 */
export function ExerciseInfoSheet({ exerciseId, onClose }: ExerciseInfoSheetProps) {
  const { data: exercise, isLoading, isError } = useExerciseDetail(exerciseId);

  const facts = exercise
    ? buildFacts(exercise.muscles, exercise.force, exercise.mechanic, exercise.equipment, exercise.level)
    : [];

  return (
    <Sheet open onClose={onClose} title={exercise?.name ?? 'Exercise'}>
      <div className="form-body training-info">
        {isLoading && <p className="section-hint">Loading…</p>}
        {isError && <p className="section-hint">Couldn't load this exercise.</p>}
        {exercise && (
          <>
            <h2 className="training-info__name">{exercise.name}</h2>

            {exercise.images.length > 0 && (
              <div className="training-info__frames">
                {exercise.images.slice(0, 2).map((path, i) => (
                  <ExerciseFrame
                    key={path}
                    path={path}
                    label={FRAME_LABELS[i] ?? `Frame ${i + 1}`}
                    exerciseName={exercise.name}
                  />
                ))}
              </div>
            )}

            {exercise.cues.length > 0 && (
              <div className="training-info__cues">
                <p className="subhead">
                  <span>Cues</span>
                </p>
                <ol>
                  {exercise.cues.map((cue, i) => (
                    <li key={i}>{cue}</li>
                  ))}
                </ol>
              </div>
            )}

            {facts.length > 0 && (
              <div className="training-info__facts-block">
                <p className="subhead">
                  <span>Facts</span>
                </p>
                <dl className="training-info__facts">
                  {facts.map((fact) => (
                    <div className="training-info__fact" key={fact.label}>
                      <dt>{fact.label}</dt>
                      <dd>{fact.value}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            )}

            {exercise.demo_url ? (
              <a
                className="training-info__demo"
                href={exercise.demo_url}
                target="_blank"
                rel="noopener noreferrer"
              >
                Watch a trusted demo ↗
              </a>
            ) : (
              // Visibly inert rather than absent, mirroring ExerciseBlock's
              // own `⊘` convention for "not wired up" -- a disabled
              // control the user can see and understand, never a dead
              // `<a>` with no `href` and never a tap that does nothing.
              <button
                type="button"
                className="training-info__demo training-info__demo--disabled"
                disabled
                aria-disabled="true"
                title="No one has pasted a trusted demo video for this exercise yet"
              >
                No demo linked
              </button>
            )}
          </>
        )}
        {/* Always present -- loading, error and empty-content states all
         * still need one reliably focusable, visible way to close, not
         * just Escape or a backdrop tap (LVTM web testing rule: verify
         * keyboard navigation). It also doubles as the regression anchor
         * for the frozen-Tab bug: with the "No demo linked" button
         * disabled above, this is the one real control Tab must land on
         * and wrap back to, never skip past into a freeze. */}
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </Sheet>
  );
}

interface Fact {
  label: string;
  value: string;
}

/** Order: who it works, then how it works, then what it needs. Anything
 * the row doesn't have (no secondary muscles, no `force`, ...) is simply
 * left out of the list -- there is no "—" placeholder anywhere here,
 * because a dash reads as "this exercise has none" when the honest
 * answer is "the dataset didn't record one." */
function buildFacts(
  muscles: { muscle: string; role: 'primary' | 'secondary' }[],
  force: string | null,
  mechanic: string | null,
  equipment: string | null,
  level: string | null,
): Fact[] {
  const byRole = (role: 'primary' | 'secondary') =>
    muscles
      .filter((m) => m.role === role)
      .map((m) => m.muscle)
      .join(', ');

  const primary = byRole('primary');
  const secondary = byRole('secondary');

  const facts: Fact[] = [];
  if (primary) facts.push({ label: 'Primary muscles', value: primary });
  if (secondary) facts.push({ label: 'Secondary muscles', value: secondary });
  if (force) facts.push({ label: 'Force', value: force });
  if (mechanic) facts.push({ label: 'Mechanic', value: mechanic });
  if (equipment) facts.push({ label: 'Equipment', value: equipment });
  if (level) facts.push({ label: 'Level', value: level });
  return facts;
}
