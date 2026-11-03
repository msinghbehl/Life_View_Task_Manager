import type { StreakPanelItem } from '../../lib/types';

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The header's one summary line: counts, then the best current Habit
 * streak among this Area's own Habits (read from the all-Areas current-state
 * list, which still carries Habits a Goal absorbed). */
export function AreaSummaryLine({
  areaId,
  goals,
  habits,
  allowances,
  habitsNow,
}: {
  areaId: number;
  goals: number;
  habits: number;
  allowances: number;
  habitsNow: StreakPanelItem[];
}) {
  const best = habitsNow
    .filter((h) => h.area_id === areaId && (h.current_streak ?? 0) > 0)
    .reduce<StreakPanelItem | null>(
      (top, h) => (top === null || (h.current_streak ?? 0) > (top.current_streak ?? 0) ? h : top),
      null,
    );
  return (
    <p className="area-summary">
      <b>{plural(goals, 'goal')}</b> · {plural(habits, 'habit')} · {plural(allowances, 'allowance')}
      {best && (
        <>
          {' '}
          · <b className="num">{best.current_streak}</b>-{best.cadence === 'week' ? 'week' : 'day'} streak on {best.name}
        </>
      )}
    </p>
  );
}
