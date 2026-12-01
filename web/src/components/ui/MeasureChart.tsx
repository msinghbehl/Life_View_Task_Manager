import './measure-chart.css';
import { useState } from 'react';
import { formatAmount } from '../../lib/units';
import {
  buildLevelSeries,
  buildSeries,
  grainLabel,
  shortDate,
  type ChartGrain,
  type MeasureKind,
} from '../../lib/measureSeries';
import type { ReadingRow, WeeklyPoint } from '../../lib/types';

interface MeasureChartProps {
  readings: ReadingRow[];
  /** A level Goal's weekly averages, the server's (LVTM-0041). */
  weekly: WeeklyPoint[];
  unit: string;
  kind: MeasureKind;
  /** Drawn as a dashed rule so progress is read against what it is aimed at. */
  targetValue: number;
  startValue: number;
}

const GRAINS: Record<MeasureKind, ChartGrain[]> = { sum: ['D', 'W', 'M'], level: ['W', 'M'] };
const PAD = 8;

/**
 * A Reading series over time (ticket 65), inline SVG: a line and a dashed
 * rule do not justify a chart engine on a phone loading over Tailscale.
 *
 * ⚠️ This draws the series and nothing else. The headline, the change and
 * the progress come from the server's `current_value` and `progress`
 * (`GoalMeasure`), because a headline read off the last plotted point
 * changed with the grain: two same-day weigh-ins showed their mean.
 *
 * ⚠️ The line is the only stretched element (`preserveAspectRatio="none"`
 * fits any width). The dots are plain elements positioned in percent, so
 * they stay round at every width instead of becoming ellipses.
 *
 * ⚠️ The x axis is TIME. Index spacing drew a 13-day gap as one step and
 * made a week with no Readings vanish at the W grain.
 */
export function MeasureChart({ readings, weekly, unit, kind, targetValue, startValue }: MeasureChartProps) {
  const [grain, setGrain] = useState<ChartGrain>(kind === 'level' ? 'W' : 'D');

  if (readings.length === 0) {
    return <p className="measure-chart__empty">No readings yet — the line starts with your first one.</p>;
  }

  // A level Goal: faint daily dots under a weekly-average line. A sum Goal: its
  // running total, every point a dot on the line.
  const level = kind === 'level' ? buildLevelSeries(readings, weekly, grain) : null;
  const points = level ? level.line : buildSeries(readings, kind, startValue, grain);
  const dots = level ? level.dots : points;
  const shown = [...dots, ...points];
  // The scale spans the series AND both bounds, so the target is always on canvas.
  const values = [...shown.map((p) => p.value), targetValue, startValue];
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const d0 = Math.min(...shown.map((p) => p.day));
  const dSpan = Math.max(...shown.map((p) => p.day)) - d0;
  const x = (day: number) => (dSpan === 0 ? 50 : ((day - d0) / dSpan) * 100);
  const y = (v: number) => PAD + (1 - (v - min) / span) * (100 - 2 * PAD);
  const first = shown.reduce((a, p) => (p.day < a.day ? p : a));
  const last = shown.reduce((a, p) => (p.day > a.day ? p : a));

  return (
    <div className="measure-chart">
      <div className="measure-chart__head">
        <p className="measure-chart__label">
          {grainLabel(kind, grain)} · dashed line is the target
        </p>
        <span className="measure-chart__grain" role="group" aria-label="Chart grain">
          {GRAINS[kind].map((g) => (
            <button
              key={g}
              type="button"
              className="measure-chart__grain-btn num"
              aria-pressed={grain === g}
              onClick={() => setGrain(g)}
            >
              {g}
            </button>
          ))}
        </span>
      </div>

      <div
        className="measure-chart__plot"
        role="img"
        aria-label={`${readings.length} readings, ${points.length} points shown. ${grainLabel(kind, grain)}.`}
      >
        <svg className="measure-chart__svg" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          <line className="measure-chart__target" x1="0" x2="100" y1={y(targetValue)} y2={y(targetValue)} />
          {points.length > 1 && (
            <polyline
              className="measure-chart__line"
              points={points.map((p) => `${x(p.day)},${y(p.value)}`).join(' ')}
            />
          )}
        </svg>
        {dots.map((p, i) => (
          <span
            key={i}
            className="measure-chart__dot"
            data-faint={level ? 'true' : undefined}
            style={{ left: `${x(p.day)}%`, top: `${y(p.value)}%` }}
            title={`${shortDate(p.iso)}: ${formatAmount(Math.round(p.value), unit)}`}
          />
        ))}
        {level && points.map((p, i) => (
          <span
            key={`avg-${i}`}
            className="measure-chart__dot"
            data-avg="true"
            style={{ left: `${x(p.day)}%`, top: `${y(p.value)}%` }}
            title={`Week avg ${shortDate(p.iso)}: ${formatAmount(Math.round(p.value), unit)}`}
          />
        ))}
      </div>

      <div className="measure-chart__axis num">
        <span>{shortDate(first.iso)}</span>
        {last.iso !== first.iso && <span>{shortDate(last.iso)}</span>}
      </div>
    </div>
  );
}
