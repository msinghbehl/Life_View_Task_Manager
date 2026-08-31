import './heatmap.css';
import { Mark } from './Mark';
import type { HeatmapDay, MarkState } from '../../lib/types';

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
        {days.map((day) => (
          <div key={day.date} role="listitem" className="heatmap__cell">
            <Mark
              state={day.state}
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
