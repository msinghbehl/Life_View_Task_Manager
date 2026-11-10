/** Small date helpers.
 *
 * ⚠️ The comment that used to sit here claimed this file "only formats
 * client-side display strings and never decides a period boundary
 * itself". That was wrong: `todayIso()` is sent to the server as the
 * `until` of every windowed query, so it decides exactly that.
 *
 * It was built on `toISOString()`, which converts to **UTC**. Every
 * evening after 5pm Pacific that returns *tomorrow*, and the server
 * refuses `until > today` — so the whole Growth page 400'd its heatmap,
 * its Area shares and its Lost/Forgone panel, and rendered "— XP" over
 * real data. Measured at 18:47 Pacific on 2026-09-07, `toISOString()`
 * gave `2026-09-08`.
 *
 * This is ticket 42's defect in the frontend: the backend was moved to
 * `core.periods.today_pacific` and the browser was never checked.
 * LVTM-0008 fixes boundaries to America/Los_Angeles for both.
 */

const PACIFIC = 'America/Los_Angeles';

/** The calendar date a `Date` falls on **in the browser's own zone** —
 * never via UTC. Used for the results of date arithmetic, where the
 * `Date` already represents a local calendar day and converting it
 * would shift it by one. */
export function isoDate(d: Date): string {
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${month}-${day}`;
}

/** Today in **Pacific**, matching the server's period boundary
 * (LVTM-0008) rather than the device's zone, so the app agrees with the
 * folds it is asking about even from another timezone. `en-CA` formats
 * as `YYYY-MM-DD`. */
export function todayIso(): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: PACIFIC,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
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

/** `YYYY-MM` → "Oct 2026". */
export function formatMonth(month: string): string {
  const [year, monthNo] = month.split('-').map(Number);
  return `${SHORT_MONTHS[monthNo - 1]} ${year}`;
}

/** `2026-11-23` -> "Nov 23". */
export function formatMonthDay(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return `${SHORT_MONTHS[d.getMonth()]} ${d.getDate()}`;
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/** `2026-11-09` -> "Mon, Nov 9". */
export function formatWeekdayDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return `${WEEKDAYS[d.getDay()]}, ${formatMonthDay(iso)}`;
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


/** The later of two ISO dates. Used to clamp a window's `since` at the
 * launch date — ISO-8601 sorts lexicographically, so no parsing. */
export function maxIso(a: string, b: string): string {
  return a > b ? a : b;
}


/** `YYYY-MM` shifted by whole months. Built through `Date` rather than
 * arithmetic on the month number, so December → January rolls the year. */
export function shiftMonth(month: string, by: number): string {
  const [year, monthNo] = month.split('-').map(Number);
  const d = new Date(year, monthNo - 1 + by, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

/** The last calendar day of `YYYY-MM`. Day 0 of the next month is the
 * last of this one, which gets February right in a leap year for free. */
export function lastDayOfMonth(month: string): string {
  const [year, monthNo] = month.split('-').map(Number);
  return isoDate(new Date(year, monthNo, 0));
}

/** "Tuesday, November 3" for the Today hero, read in Pacific like
 * `todayIso` so the page names the same day the folds are about. */
export function todayEyebrow(): string {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: PACIFIC,
    weekday: 'long',
    month: 'long',
    day: 'numeric',
  }).format(new Date());
}
