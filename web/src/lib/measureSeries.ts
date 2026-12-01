import type { Fraction, MeasureChartItem, ReadingRow, WeeklyPoint } from './types';
import { formatAmount } from './units';

export type ChartGrain = 'D' | 'W' | 'M';
export type MeasureKind = 'level' | 'sum';

export interface SeriesPoint {
  /** Whole days since 1970-01-01 of the bucket's last Reading, so the x
   * axis is spaced by TIME, never by how many points there are. */
  day: number;
  /** Full ISO date of that Reading -- a bucket key never drops the year. */
  iso: string;
  value: number;
}

const DAY_MS = 86_400_000;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const isoToDay = (iso: string): number => Math.floor(Date.parse(`${iso}T00:00:00Z`) / DAY_MS);

export function shortDate(iso: string): string {
  const [, m, d] = iso.split('-').map(Number);
  return `${MONTHS[m - 1]} ${d}`;
}

/** Monday of the ISO week, as a day number -- full-date key, so a week that
 * straddles a year boundary or recurs next year can never collide. */
function weekKey(day: number): string {
  const weekday = (new Date(day * DAY_MS).getUTCDay() + 6) % 7;
  return `w${day - weekday}`;
}

function bucketKey(iso: string, grain: ChartGrain): string {
  if (grain === 'M') return iso.slice(0, 7);
  return weekKey(isoToDay(iso));
}

/**
 * ⚠️ A `sum` Goal plots its RUNNING TOTAL (start + every Reading so far),
 * because that is what `current_value` is (LVTM-0011): averaging sessions
 * per bucket drew "28 min" for a Goal sitting at 700. A `level` Goal plots
 * the Readings themselves. At D every Reading is a point; at W and M a
 * level Goal plots each bucket's mean and a sum Goal the total as of the
 * bucket's last Reading. Nothing here feeds the headline -- that is the
 * server's `current_value`, so no grain can move it.
 */
export function buildSeries(
  readings: ReadingRow[],
  kind: MeasureKind,
  startValue: number,
  grain: ChartGrain,
): SeriesPoint[] {
  const sorted = [...readings].sort(
    (a, b) => a.occurred_on.localeCompare(b.occurred_on) || a.id - b.id,
  );
  let running = startValue;
  const samples = sorted.map((r) => {
    running += r.amount;
    return { iso: r.occurred_on, value: kind === 'sum' ? running : r.amount };
  });
  const buckets = new Map<string, typeof samples>();
  samples.forEach((s, i) => {
    // D is "every reading": two weigh-ins on one day are two points.
    const key = grain === 'D' ? `r${i}` : bucketKey(s.iso, grain);
    buckets.set(key, [...(buckets.get(key) ?? []), s]);
  });
  return [...buckets.values()].map((group) => {
    const last = group[group.length - 1];
    const value =
      kind === 'sum' || group.length === 1
        ? last.value
        : group.reduce((t, s) => t + s.value, 0) / group.length;
    return { day: isoToDay(last.iso), iso: last.iso, value };
  });
}

/** A level Goal's chart (LVTM-0041): every daily Reading is a faint dot, and
 * the line is the SERVER's weekly averages, placed mid-week. At M the weeks
 * roll up into a monthly mean of those weekly averages. The server's figures
 * are used as they are: the browser never re-averages a Reading. */
export function buildLevelSeries(
  readings: ReadingRow[],
  weekly: WeeklyPoint[],
  grain: ChartGrain,
): { dots: SeriesPoint[]; line: SeriesPoint[] } {
  const dots = [...readings]
    .sort((a, b) => a.occurred_on.localeCompare(b.occurred_on) || a.id - b.id)
    .map((r) => ({ day: isoToDay(r.occurred_on), iso: r.occurred_on, value: r.amount }));
  const weeks = weekly.map((w) => {
    const day = isoToDay(w.week_start) + 3;
    return { day, iso: new Date(day * DAY_MS).toISOString().slice(0, 10), value: w.value, month: w.week_start.slice(0, 7) };
  });
  if (grain !== 'M') return { dots, line: weeks };
  const months = new Map<string, typeof weeks>();
  weeks.forEach((w) => months.set(w.month, [...(months.get(w.month) ?? []), w]));
  const line = [...months.values()].map((group) => {
    const last = group[group.length - 1];
    return { day: last.day, iso: last.iso, value: group.reduce((t, w) => t + w.value, 0) / group.length };
  });
  return { dots, line };
}

export function grainLabel(kind: MeasureKind, grain: ChartGrain): string {
  if (kind === 'sum') {
    return grain === 'D' ? 'Running total' : grain === 'W' ? 'Running total, by week' : 'Running total, by month';
  }
  return grain === 'M' ? 'Monthly average of weeks' : 'Weekly average';
}

/** The quiet label under a level Goal's headline: which week it is the
 * average of. Null for a sum Goal. */
export function headlineLabel(m: MeasureChartItem): string | null {
  if (m.current_source === 'completed_week' && m.current_week_start) {
    return `week of ${shortDate(m.current_week_start)} avg`;
  }
  if (m.current_source === 'week_so_far') return 'this week so far';
  return m.current_source === 'start' ? 'start value' : null;
}

export function weighIns(count: number): string {
  return `${count} ${count === 1 ? 'weigh-in' : 'weigh-ins'}`;
}

export const fractionPercent = (f: Fraction): number =>
  Math.floor((200 * f.numerator + f.denominator) / (2 * f.denominator));

export interface MeasureFigures {
  current: number;
  /** current - start; the sign is the Goal's own, colouring is `good`. */
  delta: number;
  good: boolean | null;
  percent: number | null;
  /** Distance travelled toward the target (negative when moving away) and
   * the whole distance, both in the Goal's unit. */
  done: number;
  of: number;
  /** Bar fill, clamped for DRAWING only; `percent` is never clamped. */
  fill: number;
  reached: boolean;
}

export function measureFigures(m: MeasureChartItem): MeasureFigures {
  const descending = m.target_value < m.start_value;
  const delta = m.current_value - m.start_value;
  const percent = m.progress ? fractionPercent(m.progress) : null;
  const dir = descending ? -1 : 1;
  const frac = m.progress ? m.progress.numerator / m.progress.denominator : 0;
  return {
    current: m.current_value,
    delta,
    good: delta === 0 ? null : descending ? delta < 0 : delta > 0,
    percent,
    done: delta * dir,
    of: Math.abs(m.target_value - m.start_value),
    fill: Math.min(1, Math.max(0, frac)),
    reached: percent !== null && percent >= 100,
  };
}

export function signed(amount: number, unit: string): string {
  if (amount === 0) return formatAmount(0, unit);
  return `${amount < 0 ? '−' : '+'}${formatAmount(Math.abs(amount), unit)}`;
}
