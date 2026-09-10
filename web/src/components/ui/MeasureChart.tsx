import './measure-chart.css';
import { useState } from 'react';
import { formatAmount } from '../../lib/units';

export type ChartGrain = 'daily' | 'weekly' | 'monthly';

interface Reading {
  amount: number;
  occurred_on: string;
}

interface MeasureChartProps {
  readings: Reading[];
  unit: string;
  /** Drawn as a dashed rule, so progress is read against the thing it is
   * aimed at rather than against an arbitrary axis. */
  targetValue: number;
  startValue: number;
}

/**
 * A Reading series over time, at one of three grains (ticket 65).
 *
 * ⚠️ Inline SVG rather than a charting library. The project's own rule is
 * "keep dependencies minimal -- no over-engineering", and a line, some
 * dots and a dashed rule do not justify shipping a chart engine to a
 * phone that loads this over Tailscale.
 *
 * ⚠️ The grain **aggregates**, it does not filter. Weekly does not mean
 * "the last week", it means one point per week averaged from that week's
 * Readings — so a sparse series (one weigh-in most days) still draws a
 * readable trend instead of a jagged line, and every Reading is
 * represented at every grain. Nothing is hidden by changing it.
 */
export function MeasureChart({ readings, unit, targetValue, startValue }: MeasureChartProps) {
  const [grain, setGrain] = useState<ChartGrain>('daily');

  if (readings.length === 0) {
    return (
      <p className="measure-chart__empty">
        No readings yet — the line starts with your first one.
      </p>
    );
  }

  const points = aggregate(readings, grain);

  // ⚠️ The scale spans the readings AND both bounds, so the target line
  // is always on-canvas. A scale fitted to the readings alone would push
  // the target off the top the moment you got close to it — exactly when
  // seeing it matters most.
  const values = [...points.map((p) => p.value), targetValue, startValue];
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const W = 300;
  const H = 90;
  const x = (i: number) => (points.length === 1 ? W / 2 : (i / (points.length - 1)) * W);
  const y = (v: number) => H - ((v - min) / span) * H;

  const latest = points[points.length - 1].value;
  const first = points[0].value;
  const delta = latest - first;

  return (
    <div className="measure-chart">
      <div className="measure-chart__head">
        <span className="measure-chart__now num">{formatAmount(latest, unit)}</span>
        {points.length > 1 && (
          <span
            className="measure-chart__delta num"
            /* Down is good for a descending Goal, up is good for an
               ascending one — decided by the Goal's own direction, never
               by the sign of the change. */
            data-good={targetValue < startValue ? delta < 0 : delta > 0}
          >
            {delta > 0 ? '+' : ''}
            {formatAmount(delta, unit)}
          </span>
        )}
        <span className="measure-chart__grain">
          {(['daily', 'weekly', 'monthly'] as const).map((g) => (
            <button
              key={g}
              type="button"
              className="measure-chart__grain-btn"
              aria-pressed={grain === g}
              onClick={() => setGrain(g)}
            >
              {g[0].toUpperCase()}
            </button>
          ))}
        </span>
      </div>

      <svg className="measure-chart__svg" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none"
           role="img" aria-label={`${points.length} readings, ${grain}`}>
        <line className="measure-chart__target" x1="0" x2={W} y1={y(targetValue)} y2={y(targetValue)} />
        {points.length > 1 && (
          <polyline
            className="measure-chart__line"
            points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')}
          />
        )}
        {points.map((p, i) => (
          <circle key={p.label} className="measure-chart__dot" cx={x(i)} cy={y(p.value)} r="2.5">
            <title>{`${p.label}: ${formatAmount(p.value, unit)}`}</title>
          </circle>
        ))}
      </svg>

      <div className="measure-chart__axis num">
        <span>{points[0].label}</span>
        {points.length > 1 && <span>{points[points.length - 1].label}</span>}
      </div>
    </div>
  );
}

/** One point per day, ISO week, or month — averaged when a bucket holds
 * several Readings, because two weigh-ins in a day are two samples of one
 * number, not two different numbers. */
function aggregate(readings: Reading[], grain: ChartGrain): { label: string; value: number }[] {
  const buckets = new Map<string, number[]>();
  for (const r of [...readings].sort((a, b) => a.occurred_on.localeCompare(b.occurred_on))) {
    const key = bucketKey(r.occurred_on, grain);
    const found = buckets.get(key);
    if (found) found.push(r.amount);
    else buckets.set(key, [r.amount]);
  }
  return [...buckets.entries()].map(([label, values]) => ({
    label,
    value: Math.round(values.reduce((sum, v) => sum + v, 0) / values.length),
  }));
}

function bucketKey(iso: string, grain: ChartGrain): string {
  if (grain === 'monthly') return iso.slice(0, 7);
  if (grain === 'daily') return iso.slice(5);
  // ISO week, keyed by the Monday it starts on so weeks sort correctly
  // across a year boundary.
  const d = new Date(`${iso}T00:00:00`);
  const monday = new Date(d);
  monday.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return `w/c ${String(monday.getMonth() + 1).padStart(2, '0')}-${String(monday.getDate()).padStart(2, '0')}`;
}
