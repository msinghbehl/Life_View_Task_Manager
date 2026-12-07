import type { StreakPanelItem } from '../../lib/types';

/** What a streak control draws, read straight off the streak panel row. */
export interface StreakView {
  streak: number;
  best: number;
  shields: number;
  cap: number;
  /** `null` when the server sent no milestone (an older response): the
   * ring then draws no arc rather than a guessed one. */
  next: number | null;
  prev: number;
  /** Habit cadence or Allowance period, for "days" / "weeks" wording. */
  unit: 'day' | 'week' | 'month' | null;
  /** Kept in the current period: ticked today (Habit) or still in bound
   * (Allowance). Amber, the one signal for your own activity. */
  active: boolean;
  /** n-per-week progress, shown inside the ring in place of a misleading
   * streak 0 (ticket 37/102). */
  week: { done: number; required: number } | null;
  /** The milestone a Shield was just earned at, for one period only
   * (server-derived; see `shield_earned_at`). */
  earnedAt: number | null;
}

export function streakView(
  item: StreakPanelItem,
  unit: StreakView['unit'],
  active: boolean,
): StreakView {
  const weekly = item.entity_kind === 'habit' && item.cadence === 'week';
  return {
    streak: item.current_streak ?? 0,
    best: item.best_streak ?? 0,
    shields: item.shields_held ?? 0,
    cap: item.shield_cap ?? 2,
    next: item.next_shield_at ?? null,
    prev: item.prev_shield_at ?? 0,
    unit: weekly ? 'week' : unit,
    active,
    week: weekly ? { done: item.period_done ?? 0, required: item.period_required ?? 0 } : null,
    earnedAt: item.shield_earned_at ?? null,
  };
}

/** Arc fill, 0..1: weekly Habits show the week, the rest show progress
 * from the previous milestone to the next one. */
export function ringFraction(v: StreakView): number {
  if (v.week) return v.week.required > 0 ? Math.min(1, v.week.done / v.week.required) : 0;
  if (v.next === null || v.next <= v.prev) return 0;
  return Math.min(1, Math.max(0, (v.streak - v.prev) / (v.next - v.prev)));
}

const UNIT_WORD = { day: 'days', week: 'weeks', month: 'months' } as const;
export function unitWord(unit: StreakView['unit']): string {
  return unit ? UNIT_WORD[unit] : 'periods';
}

/** ", new Shield earned at 10" for an accessible name, or nothing. */
export function newShieldPhrase(v: StreakView): string {
  return v.earnedAt === null ? '' : `, new Shield earned at ${v.earnedAt}`;
}
