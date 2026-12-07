/**
 * The plan Sheet's proposal (ticket 147b D5): month-end weight targets split
 * evenly from the start weight to the end weight, in scaled integers (POUNDS
 * has one place, so 0.1 lb is `1`). The server never splits; it checks the
 * count, the order and that the last one is the target.
 *
 * `monthEnds` mirrors `core.goal_checkpoints.month_ends`, so the Sheet lists
 * exactly the Checkpoints the server will write.
 */

import type { PlanPayload } from './checkpointsApi';
import { formatMonthDay } from './dates';
import { parseAmount } from './units';

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;

function lastDay(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

function iso(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

/** Each month end from `today`'s month through `targetDate`, the last moved
 * onto `targetDate`. Empty for a past or malformed date. */
export function monthEnds(today: string, targetDate: string): string[] {
  const t = ISO.exec(today);
  if (!t || !ISO.test(targetDate) || targetDate < today) return [];
  const ends: string[] = [];
  let year = Number(t[1]);
  let month = Number(t[2]);
  for (;;) {
    const end = iso(year, month, lastDay(year, month));
    if (end >= targetDate) return [...ends, targetDate];
    ends.push(end);
    [year, month] = month === 12 ? [year + 1, 1] : [year, month + 1];
  }
}

/** `months` targets on a straight line from `start` to `target`, each rounded
 * to the unit's smallest step, a half away from the start; the last is
 * `target` exactly. */
export function splitTargets(start: number, target: number, months: number): number[] {
  const step = target - start;
  return Array.from({ length: months }, (_, i) => {
    const exact = (step * (i + 1)) / months;
    return start + Math.sign(exact) * Math.round(Math.abs(exact));
  });
}

export interface PlanForm {
  today: string;
  targetDate: string;
  start: string;
  end: string;
  /** Every month's weight but the last, which is always the end weight. */
  months: string[];
  acknowledged: boolean;
}

export type PlanResult = { ok: true; payload: PlanPayload } | { ok: false; problem: string };

/** A typed weight in scaled POUNDS, or `null` unless it reads like 215 or 215.0. */
export function parsePounds(text: string): number | null {
  if (!/^\s*\d+(\.\d)?\s*$/.test(text)) return null;
  return parseAmount(text, 'POUNDS');
}

/** The payload the server takes, or the first thing it would refuse, in
 * words. Save stays disabled until this is `ok` (ticket 145's pattern). */
export function buildPlan(f: PlanForm): PlanResult {
  const due = monthEnds(f.today, f.targetDate);
  if (due.length === 0) return { ok: false, problem: 'Pick a target date, today or later.' };
  const start = parsePounds(f.start);
  if (start === null) return { ok: false, problem: "Enter today's weight, like 215.0." };
  const end = parsePounds(f.end);
  if (end === null) return { ok: false, problem: 'Enter the end weight, like 185.0.' };
  if (start === end) return { ok: false, problem: "Today's weight and the end weight must differ." };
  const targets: number[] = [];
  let previous = start;
  for (let i = 0; i < due.length - 1; i += 1) {
    const value = parsePounds(f.months[i] ?? '');
    const between = value !== null && (value - previous) * (end - start) >= 0 && (end - value) * (end - start) >= 0;
    if (value === null || !between) {
      return {
        ok: false,
        problem: `${formatMonthDay(due[i])}'s weight must sit between the month before it and the end weight.`,
      };
    }
    targets.push(value);
    previous = value;
  }
  if (!f.acknowledged) return { ok: false, problem: 'Tick that the date and measure are permanent.' };
  return {
    ok: true,
    payload: { target_date: f.targetDate, start_value: start, target_value: end, weight_targets: [...targets, end] },
  };
}
