import './unavailable-exercises.css';
import { useTrainingPrograms } from '../../hooks/useTraining';
import { useSetExerciseUnavailable, useUnavailableExercises } from '../../hooks/useExerciseAvailability';

interface UnavailableExercisesProps {
  areaId: number;
}

/**
 * Ticket 123: the exercises flagged "not available at my gym" from `/train`'s
 * ⊘, read back so the list can be handed over and a human decides what to
 * swap. Deliberately quiet -- renders nothing while the list is empty, and
 * only on an Area with a live, active training Program (as `CoveragePanel`).
 *
 * ⚠️ Nothing here swaps anything (LVTM-0035: the band audits, never
 * generates), and it is not a failure state, so never `--bad`.
 */
export function UnavailableExercises({ areaId }: UnavailableExercisesProps) {
  const { data: programs } = useTrainingPrograms();
  const hasProgram = programs?.some((p) => !p.deleted && p.active && p.area_id === areaId);
  const { data: rows } = useUnavailableExercises();
  const restore = useSetExerciseUnavailable();

  if (!hasProgram || !rows || rows.length === 0) return null;

  return (
    <section className="section panel unavailable-exercises" aria-labelledby="unavailable-heading">
      <h2 className="eyebrow" id="unavailable-heading">
        <span>Not at my gym</span>
        <span className="n">{rows.length}</span>
      </h2>
      <ul className="rows unavailable-exercises__rows">
        {rows.map((r) => (
          <li key={r.exercise_id}>
            <span className="row-name">{r.name}</span>
            {r.equipment && <span className="unavailable-exercises__equipment">{r.equipment}</span>}
            {r.noted_on && <span className="num unavailable-exercises__date">{r.noted_on}</span>}
            <button
              type="button"
              className="unavailable-exercises__restore"
              aria-label={`Bring ${r.name} back`}
              disabled={restore.isPending}
              onClick={() =>
                restore.mutate({
                  exerciseId: r.exercise_id,
                  unavailable: false,
                  name: r.name,
                  equipment: r.equipment,
                })
              }
            >
              bring back
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
