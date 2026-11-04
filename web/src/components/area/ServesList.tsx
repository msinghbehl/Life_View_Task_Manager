import { HabitRow } from './HabitRow';
import { AllowanceRow } from './AllowanceRow';
import type { RowLookup } from './areaRows';
import type { GoalProgressItem } from '../../lib/types';

/** "What serves it" -- the Habits and Allowances linked to a Goal, drawn
 * inside that Goal's block and nowhere else on this page (LVTM-0019). */
export function ServesList({ linked, lookup }: { linked: GoalProgressItem['linked']; lookup: RowLookup }) {
  const { habits, allowances, tasks } = linked;
  if (habits.length + allowances.length + tasks.length === 0) return null;
  return (
    <div className="serves">
      <h3 className="serves__title">What serves it</h3>
      <ul className="area-rows">
        {habits.map((h) => (
          <HabitRow
            key={`h${h.id}`}
            name={h.name}
            outcomes={lookup.habitOutcomes.get(h.id)}
            now={lookup.habitNow.get(h.id)}
          />
        ))}
        {allowances.map((a) => (
          <AllowanceRow
            key={`a${a.id}`}
            name={a.name}
            gauge={lookup.gauges.get(a.id)}
            outcomes={lookup.allowanceOutcomes.get(a.id)}
            now={lookup.allowanceNow.get(a.id)}
          />
        ))}
        {tasks.map((t) => (
          <li key={`t${t.id}`} className="area-row">
            <span className="area-row__name" data-row-name>
              {t.name}
              <small>task</small>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
