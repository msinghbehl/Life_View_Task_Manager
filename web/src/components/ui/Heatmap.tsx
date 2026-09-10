import './heatmap.css';
import { Mark } from './Mark';
import { HEATMAP_STATE_TO_MARK, type HeatmapDay, type MarkState } from '../../lib/types';

const LEGEND: { state: MarkState; label: string }[] = [
  { state: 'none', label: 'Nothing was due' },
  { state: 'miss', label: 'Required, none met' },
  { state: 'part', label: 'Partly satisfied' },
  { state: 'met', label: 'All satisfied' },
  { state: 'shield', label: 'Shielded' },
  { state: 'pause', label: 'Paused' },
];

interface HeatmapProps {
  days: HeatmapDay[];
  onSelectDay?: (day: HeatmapDay) => void;
  selected?: string | null;
}

/**
 * The XP economy drawn a second way (LVTM-0022) — 7 columns, weeks
 * running downward, Sunday-first, width-capped at ~236px so a phone's
 * seven columns land near a 30px cell rather than the void "~10px"
 * premise LVTM-0028 retired.
 */
export function Heatmap({ days, onSelectDay, selected }: HeatmapProps) {
  return (
    <div className="heatmap">
      <div className="heatmap__cols" aria-hidden="true">
        {['S', 'M', 'T', 'W', 'T', 'F', 'S'].map((d, i) => (
          <span key={i}>{d}</span>
        ))}
      </div>
      {/*
       * ⚠️ `role="list"`/`role="listitem"`, not `role="grid"`: a real
       * ARIA grid requires row/cell children (`aria-required-children`)
       * this simple 7-column layout never provides, and this component
       * implements no 2D arrow-key navigation to justify the grid
       * pattern anyway. `.heatmap__cell` uses `display: contents` so the
       * wrapper stays out of the CSS grid's own box layout while still
       * carrying its own accessibility-tree role -- the interactive
       * "today" cell keeps its native `button` semantics nested inside,
       * rather than a `role` override stripping them.
       */}
      <div className="heatmap__grid" role="list" aria-label="Consistency heatmap">
        {/*
         * ⚠️ Blank leading cells so the first day lands in its OWN
         * weekday column. Without them the grid simply filled from
         * column 1, so a series starting on a Monday drew its first mark
         * under "S" and every column header was off by one — a calendar
         * that silently disagrees with its own axis is worse than no
         * axis at all.
         *
         * `getDay()` is already Sunday-first (0 = Sunday), matching the
         * header, so the offset is the value itself. Parsed as local
         * midnight, never `new Date(iso)`, which is UTC and would shift
         * the weekday for anyone west of Greenwich — the same defect
         * ticket 56 fixed in `todayIso`.
         */}
        {Array.from({ length: leadingBlanks(days) }, (_, i) => (
          <span key={`blank-${i}`} className="heatmap__blank" aria-hidden="true" />
        ))}
        {days.map((day) => (
          <div key={day.date} role="listitem" className="heatmap__cell">
            <Mark
              state={HEATMAP_STATE_TO_MARK[day.state]}
              size="cell"
              onClick={onSelectDay ? () => onSelectDay(day) : undefined}
              label={`${day.date}, ${day.state}`}
            />
          </div>
        ))}
      </div>
      <ul className="heatmap__legend">
        {LEGEND.map(({ state, label }) => (
          <li key={state}>
            <Mark state={state} size="strip" />
            <span>{label}</span>
          </li>
        ))}
      </ul>
      {selected && <div className="heatmap__daysheet">{/* day detail slot */}</div>}
    </div>
  );
}


/** How many empty columns precede the first day, so the grid lines up
 * with the Sunday-first header. */
function leadingBlanks(days: HeatmapDay[]): number {
  if (days.length === 0) return 0;
  return new Date(`${days[0].date}T00:00:00`).getDay();
}
