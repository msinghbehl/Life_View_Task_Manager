import { useHabitTick } from '../../hooks/useCommitmentEdits';
import { TickGlyph } from './TickGlyph';
import { tickClass, useJustDone } from './tickState';

interface HabitTickProps {
  habitId: number;
  day: string;
  done: boolean;
  name: string;
  /** Nothing is SCHEDULED — an unscheduled weekday, or a Habit that has
   * not started. No control at all, because there is no period to log
   * against.
   *
   * ⚠️ **Not the same as paused** (ticket 115). A paused or frozen period
   * exists and is merely not owed; LVTM-0024's "met wins over paused"
   * means logging it still closes MET and still earns, so it keeps its
   * tick. Conflating the two blanked the control on every rest day and
   * made a rest day the one day you could not log anything. */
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
  const { justDone, markDone, reset } = useJustDone();

  if (notDue) return <span className="task-check task-check--none" aria-hidden="true" />;

  return (
    <button
      type="button"
      className={tickClass(done, justDone)}
      aria-label={done ? `Un-mark "${name}" done` : `Mark "${name}" done`}
      aria-pressed={done}
      disabled={pending}
      title={failed ? "Couldn't save that — try again" : undefined}
      onClick={() => {
        if (done) {
          reset();
          untick.mutate();
        } else {
          tick.mutate(undefined, { onSuccess: markDone });
        }
      }}
    >
      {pending ? '…' : <TickGlyph burst={done && justDone} onSettled={reset} />}
    </button>
  );
}
