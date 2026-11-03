import { formatShort, formatSince, lastDayOfMonth } from '../../lib/dates';
import type { MonthBreakdown } from '../../lib/monthlyApi';

/** `+12` / `−3` / `0`, a typographic minus so a signed column of
 * figures stays one width in Plex Mono. */
export function signed(n: number): string {
  if (n > 0) return `+${n}`;
  if (n < 0) return `−${-n}`;
  return '0';
}

const LONG = new Intl.DateTimeFormat('en-US', { month: 'long', year: 'numeric' });
const SHORT = new Intl.DateTimeFormat('en-US', { month: 'short' });

const monthStart = (month: string): Date => new Date(`${month}-01T12:00:00`);

/** `2026-10` to "October 2026". */
export const longMonth = (month: string): string => LONG.format(monthStart(month));
/** `2026-10` to "Oct". */
export const shortMonth = (month: string): string => SHORT.format(monthStart(month));

/** What part of the month a figure covers, when it is not all of it:
 * the month still running reads "to date", the launch month "since
 * Sep 7". A partial month must never pass for a whole one. */
export function coverage(m: MonthBreakdown, today: string): string {
  const notes: string[] = [];
  if (m.since !== `${m.month}-01`) notes.push(formatSince(m.since));
  if (m.until !== lastDayOfMonth(m.month)) {
    notes.push(m.until === today ? 'to date' : `to ${formatShort(m.until)}`);
  }
  return notes.join(' · ');
}
