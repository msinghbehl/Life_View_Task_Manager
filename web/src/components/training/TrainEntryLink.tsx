import { Link } from 'react-router-dom';
import { useTrainingPrograms } from '../../hooks/useTraining';

interface TrainEntryLinkProps {
  /** Today's Gym Habit row (LVTM-0032's own wording) -- matches a
   * Program by its optional `habit_id` link. */
  habitId?: number;
  /** The Fitness Area page's row -- matches a Program by `area_id`. */
  areaId?: number;
  className?: string;
  /** Ticket 113. A second, small affordance next to "Train →" on the
   * Area page only -- reuses the SAME matched Program this component
   * already resolved, rather than a second `useTrainingPrograms` call
   * site duplicating the lookup. Omitted on Today's Gym Habit row,
   * which has no room for a periodic review link. */
  withBlockReview?: boolean;
}

/**
 * Ticket 107's two named entry points into `/train`, sharing one lookup
 * so neither page re-fetches `GET /programs` on its own. Renders nothing
 * at all when no live, active Program matches -- today's live database
 * has zero Programs seeded (107a/b/c add no demo data), and a dead link
 * into an empty `/train` would be exactly the "fake control" requirement
 * 4 refuses.
 */
export function TrainEntryLink({ habitId, areaId, className, withBlockReview }: TrainEntryLinkProps) {
  const { data: programs } = useTrainingPrograms();
  const program = programs?.find(
    (p) =>
      !p.deleted &&
      p.active &&
      (habitId != null ? p.habit_id === habitId : areaId != null ? p.area_id === areaId : false),
  );
  if (!program) return null;

  return (
    <>
      <Link to={`/train?program_id=${program.id}`} className={`train-entry${className ? ` ${className}` : ''}`}>
        Train <span aria-hidden="true">→</span>
      </Link>
      {withBlockReview && (
        <Link to={`/block-review?program_id=${program.id}`} className="train-entry train-entry--secondary">
          Block review <span aria-hidden="true">→</span>
        </Link>
      )}
    </>
  );
}
