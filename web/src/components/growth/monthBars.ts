import type { MonthBreakdown } from '../../lib/monthlyApi';

export type MonthView = 'growth' | 'earned-lost' | 'lost';
export type Series = 'earned' | 'lost';

export const MONTH_VIEWS: readonly { id: MonthView; label: string }[] = [
  { id: 'growth', label: 'Growth' },
  { id: 'earned-lost', label: 'Earned & lost' },
  { id: 'lost', label: 'Lost' },
];

/** `growth_xp` is net and `lost_xp` is non-positive, so what a month
 * earned is derived here and never stored: net plus what was lost. */
export const earnedOf = (m: MonthBreakdown): number => m.growth_xp - m.lost_xp;
export const lostOf = (m: MonthBreakdown): number => -m.lost_xp;

/** One month's bars. `up` rises from the zero line, `down` falls below
 * it; both are non-negative magnitudes. */
export interface MonthBar {
  up: number;
  upSeries: Series;
  down: number;
  downSeries: Series;
}

export function barFor(m: MonthBreakdown, view: MonthView): MonthBar {
  switch (view) {
    case 'growth':
      return m.growth_xp >= 0
        ? { up: m.growth_xp, upSeries: 'earned', down: 0, downSeries: 'lost' }
        : { up: 0, upSeries: 'earned', down: -m.growth_xp, downSeries: 'lost' };
    case 'earned-lost':
      return { up: earnedOf(m), upSeries: 'earned', down: lostOf(m), downSeries: 'lost' };
    case 'lost':
      return { up: lostOf(m), upSeries: 'lost', down: 0, downSeries: 'lost' };
  }
}

/** Rounds up to 1, 2, 4, 6, 8 or 10 times a power of ten, so the
 * half-way gridline is a whole number. */
export function niceCeil(v: number): number {
  if (v <= 0) return 0;
  const p = 10 ** Math.floor(Math.log10(v));
  const steps = p === 1 ? [2, 4, 6, 8, 10] : [1, 2, 4, 6, 8, 10];
  const step = steps.find((s) => s * p >= v) ?? 10;
  return step * p;
}

export interface MonthScale {
  top: number;
  bottom: number;
  /** Gridline values, top to bottom: top, top/2, 0, then -bottom when it
   * sits far enough below zero for its label not to overprint the 0. */
  ticks: number[];
}

/** Below this share of the plot, a -bottom label collides with the 0. */
const MIN_BOTTOM_TICK_SHARE = 0.09;

/** One scale across every month, so scrolling never rescales a bar. */
export function scaleFor(months: readonly MonthBreakdown[], view: MonthView): MonthScale {
  const bars = months.map((m) => barFor(m, view));
  const top = niceCeil(Math.max(0, ...bars.map((b) => b.up))) || 2;
  const bottom = niceCeil(Math.max(0, ...bars.map((b) => b.down)));
  const roomBelow = bottom / (top + bottom) >= MIN_BOTTOM_TICK_SHARE;
  return { top, bottom, ticks: [top, top / 2, 0, ...(roomBelow ? [-bottom] : [])] };
}

/** A value's distance from the top of the plot, as a percentage. */
export function offsetPct(scale: MonthScale, value: number): number {
  return ((scale.top - value) / (scale.top + scale.bottom)) * 100;
}

/** A bar's length as a percentage of the plot's height. */
export function lengthPct(scale: MonthScale, magnitude: number): number {
  return (magnitude / (scale.top + scale.bottom)) * 100;
}
