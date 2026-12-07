import './heatmap.css';
import { Mark } from './Mark';
import { HEATMAP_STATE_TO_MARK, type HeatmapDay } from '../../lib/types';

interface MonthCalendarProps {
  /** The month being shown, `YYYY-MM`. */
  month: string;
  days: HeatmapDay[];
  /** `null` disables the arrow — there is nothing before the launch
   * month, and nothing after the current one. */
  onPrev: (() => void) | null;
  onNext: (() => void) | null;
  onSelectDay?: (day: HeatmapDay) => void;
  today: string;
}

const WEEKDAYS = ['S', 'M', 'T', 'W', 'T', 'F', 'S'];

/**
 * One month of Marks, laid out as a real calendar (ticket 67).
 *
 * ⚠️ Replaces a flat run of cells that filled from column 1 regardless of
 * date. Even once [66](../../../updates/shipped/66-bug-the-consistency-heatmap-was-invisible.md)
 * aligned the first cell to its weekday, a series longer than a week
 * wrapped without any sense of *which* week — you could see four marks
 * but not which Tuesday you missed.
 *
 * ⚠️ Arrows are disabled rather than hidden at the ends. A missing
 * control reads as a rendering fault; a greyed one says "this is the
 * edge", and the edge is real — nothing exists before the day the system
 * started (LVTM-0016: it begins empty, with no imported history).
 */
export function MonthCalendar({
  month,
  days,
  onPrev,
  onNext,
  onSelectDay,
  today,
}: MonthCalendarProps) {
  const byDate = new Map(days.map((d) => [d.date, d]));
  const [year, monthNo] = month.split('-').map(Number);
  // Day 0 of the NEXT month is the last day of this one — avoids a table
  // of month lengths and gets February right in a leap year for free.
  const daysInMonth = new Date(year, monthNo, 0).getDate();
  const leading = new Date(year, monthNo - 1, 1).getDay();

  return (
    <div className="heatmap">
      <div className="cal__head">
        <button
          type="button"
          className="cal__nav"
          onClick={onPrev ?? undefined}
          disabled={!onPrev}
          aria-label="Previous month"
        >
          ‹
        </button>
        <span className="cal__label">
          {new Date(year, monthNo - 1, 1).toLocaleDateString('en-US', {
            month: 'long',
            year: 'numeric',
          })}
        </span>
        <button
          type="button"
          className="cal__nav"
          onClick={onNext ?? undefined}
          disabled={!onNext}
          aria-label="Next month"
        >
          ›
        </button>
      </div>

      <div className="heatmap__cols" aria-hidden="true">
        {WEEKDAYS.map((d, i) => (
          <span key={i}>{d}</span>
        ))}
      </div>

      <div className="heatmap__grid" role="list" aria-label={`Consistency for ${month}`}>
        {Array.from({ length: leading }, (_, i) => (
          <span key={`b${i}`} className="heatmap__blank" aria-hidden="true" />
        ))}
        {Array.from({ length: daysInMonth }, (_, i) => {
          const iso = `${month}-${String(i + 1).padStart(2, '0')}`;
          const day = byDate.get(iso);
          // ⚠️ A day with no row is not "nothing was due" — it is outside
          // the tracked range entirely (before launch, or still to come).
          // Drawing it as a real Mark would invent a verdict for a day
          // the system never judged.
          if (!day) {
            return (
              <span key={iso} className="cal__out" aria-hidden="true">
                {i + 1}
              </span>
            );
          }
          return (
            <div key={iso} role="listitem" className="heatmap__cell">
              <Mark
                state={HEATMAP_STATE_TO_MARK[day.state]}
                size="cell"
                today={iso === today}
                onClick={onSelectDay ? () => onSelectDay(day) : undefined}
                label={`${iso}, ${day.state}`}
              />
            </div>
          );
        })}
      </div>
    </div>
  );
}
