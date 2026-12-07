import { useFilteredList, useRemainingGauge, useStreakPanel } from '../../hooks/useWidgets';
import { commitmentCounts } from './commitmentCounts';

const R = 30;
const CIRC = 2 * Math.PI * R;

/** Today's "n of m" with a ring, folded from the same three queries the
 * `Today` period group renders (same keys, so react-query serves one
 * request, not two). Renders its status line to the left of the ring and
 * takes the freeze control as children so it sits under that line.
 *
 * ⚠️ Counts only the `day` group, which is what "left today" means; the
 * week and month groups have their own headings and counters. */
export function TodayProgress({ children }: { children?: React.ReactNode }) {
  const { data: gauges } = useRemainingGauge({ all_areas: true });
  const { data: habits } = useStreakPanel({ all_areas: true }, 'habit', 'today');
  const { data: tasks } = useFilteredList(
    { all_areas: true },
    { status: 'all', window: 'today', sort: 'urgency' },
  );

  const c = commitmentCounts(
    (habits?.items ?? []).filter((h) => h.cadence === 'day'),
    (gauges?.items ?? []).filter((g) => g.period === 'day'),
    tasks?.items ?? [],
  );
  const loaded = !!gauges && !!habits;
  const complete = loaded && c.due > 0 && c.done >= c.due;
  const left = Math.max(0, c.due - c.done);
  const status = !loaded ? (
    ' '
  ) : c.due === 0 ? (
    'Nothing due today.'
  ) : complete ? (
    'Day complete.'
  ) : (
    <>
      <span className="num">{left}</span> left today
    </>
  );
  const fraction = c.due > 0 ? Math.min(1, c.done / c.due) : 0;

  return (
    <div className="hero__body">
      <div className="hero__text">
        <p className="hero__status" data-complete={complete ? 'yes' : undefined}>
          {status}
        </p>
        {children}
      </div>
      {loaded && c.due > 0 && (
        <div className="ring" data-complete={complete ? 'yes' : undefined}>
          <svg
            viewBox="0 0 72 72"
            role="img"
            aria-label={`${c.done} of ${c.due} done today`}
          >
            <defs>
              <linearGradient id="ring-dusk" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" style={{ stopColor: 'var(--fill)' }} />
                <stop offset="100%" style={{ stopColor: 'var(--fill-2)' }} />
              </linearGradient>
            </defs>
            <circle className="ring__track" cx="36" cy="36" r={R} />
            <circle
              className="ring__val"
              cx="36"
              cy="36"
              r={R}
              strokeDasharray={CIRC}
              strokeDashoffset={CIRC * (1 - fraction)}
            />
          </svg>
          <span className="ring__label num" aria-hidden="true">
            {c.done}/{c.due}
          </span>
        </div>
      )}
    </div>
  );
}
