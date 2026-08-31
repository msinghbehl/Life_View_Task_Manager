/** Small date helpers — all pure, all operating on plain `Date`/ISO
 * strings in the browser's local calendar day (America/Los_Angeles is
 * the server's own period-boundary timezone per LVTM-0008; this file
 * only formats client-side display strings and never decides a period
 * boundary itself). */

export function isoDate(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function todayIso(): string {
  return isoDate(new Date());
}

export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  return isoDate(d);
}

/** The most recent Sunday on/before `iso` — the heatmap's "weeks run
 * downward, Sunday-first" grid (LVTM-0022/0008) needs its `since` date
 * aligned so week rows don't skew. */
export function startOfWeekSunday(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() - d.getDay());
  return isoDate(d);
}

const SHORT_MONTHS = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
];

/** "31 Aug" / "Jul 31" style short date — used for `since` labels and
 * supersede-effective-date confirmations. */
export function formatShort(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return `${d.getDate()} ${SHORT_MONTHS[d.getMonth()]}`;
}

export function formatSince(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return `since ${SHORT_MONTHS[d.getMonth()]} ${d.getDate()}`;
}

/**
 * The real computed effective date for a Supersede — CONTEXT.md's own
 * definition: "the next boundary of the smallest unit the field divides
 * into: the next day for a divisible quantity, the next period for an
 * indivisible count." Never hardcoded, and never chosen by the size of
 * the edit (LVTM-0025).
 */
export function nextBoundary(today: string, granularity: 'day' | 'week' | 'month'): string {
  if (granularity === 'day') return addDays(today, 1);
  const d = new Date(`${today}T00:00:00`);
  if (granularity === 'week') {
    const untilSunday = 7 - d.getDay();
    return addDays(today, untilSunday === 0 ? 7 : untilSunday);
  }
  // month: first of next calendar month
  const next = new Date(d.getFullYear(), d.getMonth() + 1, 1);
  return isoDate(next);
}

export function windowSince(today: string, window: '30d' | '6mo' | '1yr' | 'all', launchDate: string): string {
  if (window === 'all') return launchDate;
  const d = new Date(`${today}T00:00:00`);
  if (window === '30d') return addDays(today, -30);
  if (window === '6mo') {
    d.setMonth(d.getMonth() - 6);
    return isoDate(d);
  }
  d.setFullYear(d.getFullYear() - 1);
  return isoDate(d);
}
