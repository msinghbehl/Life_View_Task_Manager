import { useHabitTick } from '../../hooks/useCommitmentEdits';

interface HabitTickProps {
  habitId: number;
  day: string;
  done: boolean;
  name: string;
  /** Nothing is due — an unscheduled weekday, or a paused/frozen period.
   * No control at all, rather than one that would log against a period
   * the system is not counting. */
  notDue: boolean;
}

/**
 * The one-tap tick for a Habit row (ticket 90).
 *
 * ⚠️ `Today` listed every Habit and offered **no way to complete one**
 * from either device — the only surfaces were Telegram and a terminal.
 * Tasks got this control in ticket 50; Habits never did.
 *
 * ⚠️ It toggles. Un-ticking is not a second feature but the whole point
 * of the request ("or unmark if pressed by mistake") — and a control that
 * can only ever tick is exactly the one-way affordance this ticket
 * exists to remove.
 *
 * ⚠️ Un-ticking is a **Correction**, not the inverse of the tick: it may
 * lower `best_streak` where ticking never can (LVTM-0027). That is right
 * — a peak that survived its own mis-tap would be a record of mis-taps.
 */
export function HabitTick({ habitId, day, done, name, notDue }: HabitTickProps) {
  const { tick, untick } = useHabitTick(habitId, day);
  const pending = tick.isPending || untick.isPending;
  const failed = tick.isError || untick.isError;

  if (notDue) return <span className="task-check task-check--none" aria-hidden="true" />;

  return (
    <button
      type="button"
      className={`task-check${done ? ' task-check--done' : ''}`}
      aria-label={done ? `Un-mark "${name}" done` : `Mark "${name}" done`}
      aria-pressed={done}
      disabled={pending}
      title={failed ? "Couldn't save that — try again" : undefined}
      onClick={() => (done ? untick.mutate() : tick.mutate())}
    >
      {pending ? '…' : done ? '✓' : ''}
    </button>
  );
}
