import { Link } from 'react-router-dom';
import { useTrainingPrograms } from '../../hooks/useTraining';

interface TrainEntryLinkProps {
  /** Today's Gym Habit row (LVTM-0032's own wording) -- matches a
   * Program by its optional `habit_id` link. */
  habitId?: number;
  /** The Fitness Area page's row -- matches a Program by `area_id`. */
  areaId?: number;
  className?: string;
}

/**
 * Ticket 107's two named entry points into `/train`, sharing one lookup
 * so neither page re-fetches `GET /programs` on its own. Renders nothing
 * at all when no live, active Program matches -- today's live database
 * has zero Programs seeded (107a/b/c add no demo data), and a dead link
 * into an empty `/train` would be exactly the "fake control" requirement
 * 4 refuses.
 */
export function TrainEntryLink({ habitId, areaId, className }: TrainEntryLinkProps) {
  const { data: programs } = useTrainingPrograms();
  const program = programs?.find(
    (p) =>
      !p.deleted &&
      p.active &&
      (habitId != null ? p.habit_id === habitId : areaId != null ? p.area_id === areaId : false),
  );
  if (!program) return null;

  return (
    <Link to={`/train?program_id=${program.id}`} className={`train-entry${className ? ` ${className}` : ''}`}>
      Train <span aria-hidden="true">→</span>
    </Link>
  );
}
