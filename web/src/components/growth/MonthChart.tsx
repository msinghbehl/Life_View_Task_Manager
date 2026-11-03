import { useEffect, useRef, type CSSProperties, type KeyboardEvent } from 'react';
import type { MonthBreakdown } from '../../lib/monthlyApi';
import {
  barFor, earnedOf, lengthPct, lostOf, offsetPct, scaleFor,
  type MonthScale, type MonthView,
} from './monthBars';
import { longMonth, shortMonth, signed } from './monthFigures';

interface MonthChartProps {
  months: readonly MonthBreakdown[];
  view: MonthView;
  selected: number;
  onSelect: (index: number) => void;
}

const pct = (n: number) => `${n}%`;

function ariaLabel(m: MonthBreakdown): string {
  const to = m.partial ? ', to date' : '';
  return `${longMonth(m.month)}: net ${signed(m.growth_xp)} XP, earned ${earnedOf(m)}, lost ${lostOf(m)}${to}`;
}

function Bars({ m, view, scale }: { m: MonthBreakdown; view: MonthView; scale: MonthScale }) {
  const bar = barFor(m, view);
  const part = m.partial ? ' mbm-bar--partial' : '';
  return (
    <>
      <span
        className={`mbm-bar mbm-bar--up mbm-bar--${bar.upSeries}${part}`}
        data-bar="up"
        style={{ top: pct(offsetPct(scale, bar.up)), height: pct(lengthPct(scale, bar.up)) }}
      />
      <span
        className={`mbm-bar mbm-bar--down mbm-bar--${bar.downSeries}${part}`}
        data-bar="down"
        style={{ top: pct(offsetPct(scale, 0)), height: pct(lengthPct(scale, bar.down)) }}
      />
    </>
  );
}

/** One bar per month on a single shared scale. The axis stays put; the
 * strip scrolls, snapped, and opens on the selected month. */
export function MonthChart({ months, view, selected, onSelect }: MonthChartProps) {
  const scroller = useRef<HTMLDivElement>(null);
  const slots = useRef<(HTMLButtonElement | null)[]>([]);
  const mounted = useRef(false);
  const focusAfter = useRef(false);
  const scale = scaleFor(months, view);

  useEffect(() => {
    const strip = scroller.current;
    const slot = slots.current[selected];
    if (!strip || !slot) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const left = slot.offsetLeft - strip.clientWidth / 2 + slot.offsetWidth / 2;
    strip.scrollTo({ left, behavior: mounted.current && !reduce ? 'smooth' : 'auto' });
    mounted.current = true;
    if (focusAfter.current) slot.focus();
    focusAfter.current = false;
  }, [selected]);

  const onKeyDown = (e: KeyboardEvent) => {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const next = Math.max(0, Math.min(months.length - 1, selected + step));
    focusAfter.current = true;
    onSelect(next);
  };

  return (
    <div className="mbm-chart" style={{ '--zero': pct(offsetPct(scale, 0)) } as CSSProperties}>
      <div className="mbm-chart__axis num" aria-hidden="true">
        {scale.ticks.map((t) => (
          <span key={t} style={{ top: pct(offsetPct(scale, t)) }}>{signed(t).replace('+', '')}</span>
        ))}
      </div>
      <div className="mbm-chart__scroller" ref={scroller}>
        <div className="mbm-chart__plot" data-testid="month-plot" onKeyDown={onKeyDown}>
          <div className="mbm-chart__field" aria-hidden="true">
            {scale.ticks.map((t) => (
              <span
                key={t}
                className={`mbm-chart__grid${t === 0 ? ' mbm-chart__grid--zero' : ''}`}
                style={{ top: pct(offsetPct(scale, t)) }}
              />
            ))}
          </div>
          {months.map((m, i) => {
            const newYear = i === 0 || m.month.endsWith('-01');
            return (
              <button
                key={m.month}
                type="button"
                ref={(el) => { slots.current[i] = el; }}
                className="mbm-slot"
                data-month={m.month}
                aria-pressed={i === selected}
                aria-label={ariaLabel(m)}
                tabIndex={i === selected ? 0 : -1}
                onClick={() => onSelect(i)}
              >
                <span className="mbm-slot__bars" aria-hidden="true">
                  <Bars m={m} view={view} scale={scale} />
                </span>
                <span className="mbm-slot__month" aria-hidden="true">{shortMonth(m.month)}</span>
                {newYear && (
                  <span className="mbm-slot__year num" aria-hidden="true">{m.month.slice(0, 4)}</span>
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
