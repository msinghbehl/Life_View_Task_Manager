import type { ItemRow, RemainingGaugeItem, StreakPanelItem } from '../../lib/types';

export interface CommitmentCounts {
  habitsDone: number;
  habitsDue: number;
  tasksDone: number;
  gaugesOk: number;
  gaugesDue: number;
  over: number;
  done: number;
  due: number;
}

/** One period group's "n/m done", folded from the rows the group renders.
 * The group heading and Today's progress ring both read this, so the two
 * cannot disagree about what is left.
 *
 * ⚠️ Both Allowance directions count as achieved, at opposite ends of the
 * same bar (ticket 55, user decision — this reverses 52 D2, which had
 * excluded Caps on the argument that you cannot "complete" a limit). A Cap
 * counts while `remaining >= 0`; a Floor counts only once it has reached
 * its minimum (`remaining <= 0`). Same comparison, opposite sign, because
 * the bound means opposite things.
 *
 * ⚠️ A paused Habit or Allowance is not DUE, so it leaves the denominator:
 * a counter that includes what you have set aside can never reach its own
 * total. */
export function commitmentCounts(
  habits: StreakPanelItem[],
  gauges: RemainingGaugeItem[],
  tasks: ItemRow[],
): CommitmentCounts {
  const habitsDone = habits.filter(
    (h) =>
      (h.period_required ?? 0) > 0 && !h.paused && (h.period_done ?? 0) >= (h.period_required ?? 0),
  ).length;
  const habitsDue = habits.filter((h) => (h.period_required ?? 0) > 0 && !h.paused).length;
  const tasksDone = tasks.filter((i) => i.status === 'Done').length;
  const gaugesOk = gauges.filter(
    (g) => !g.paused && (g.direction === 'cap' ? g.remaining >= 0 : g.remaining <= 0),
  ).length;
  const gaugesDue = gauges.filter((g) => !g.paused).length;
  const over = gauges.filter((g) => g.direction === 'cap' && g.remaining < 0).length;
  return {
    habitsDone,
    habitsDue,
    tasksDone,
    gaugesOk,
    gaugesDue,
    over,
    done: habitsDone + tasksDone + gaugesOk,
    due: habitsDue + tasks.length + gaugesDue,
  };
}
