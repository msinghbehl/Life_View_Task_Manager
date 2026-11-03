import { StreakStrip } from '../ui/StreakStrip';
import { habitText } from './areaRows';
import type { PeriodOutcome, StreakPanelItem } from '../../lib/types';

/** One Habit: name and cadence, the streak in words, then the strip. */
export function HabitRow({
  name,
  outcomes,
  now,
}: {
  name: string;
  outcomes: PeriodOutcome[] | undefined;
  now: StreakPanelItem | undefined;
}) {
  const { sub, streak } = habitText(now);
  return (
    <li className="area-row">
      <span className="area-row__name" data-row-name>
        {name}
        {sub && <small>{sub}</small>}
      </span>
      <span className="area-row__streak">
        {streak ? (
          <>
            <b className="num">{streak.lead}</b> {streak.text}
          </>
        ) : (
          <span className="num">—</span>
        )}
      </span>
      {outcomes && outcomes.length > 0 && (
        <span className="area-row__wide">
          <StreakStrip outcomes={outcomes} />
        </span>
      )}
    </li>
  );
}
