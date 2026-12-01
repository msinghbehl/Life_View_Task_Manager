/**
 * The Countdown (ticket 147c; LVTM-0037): `GET /countdown` and the Goal's
 * "Count down every morning" switch. Served by `api_routes/countdown.py`;
 * every figure is `core.countdown`'s fold, and the level is the server's.
 * Amounts are scaled integers (LVTM-0007) in the named unit.
 *
 * ⚠️ Nothing here refreshes a screen: `lib/queryClient.ts` invalidates every
 * query after any mutation.
 */
import { api } from './apiClient';
import type { Verdict } from './checkpointsApi';

export type CountdownLevel = 'on_pace' | 'at_risk' | 'missed';

export interface CountdownWeek {
  habit_id: number;
  cadence: 'day' | 'week';
  done: number;
  required: number;
  paused: boolean;
  period_end: string | null;
  /** Today included; `null` with `slack` when nothing is due. */
  days_left: number | null;
  slack: number | null;
}

export interface CountdownLift {
  exercise_id: number;
  name: string;
  kind: 'weighted' | 'bodyweight' | 'timed';
  bar: { load: number; reps: number; on: string } | null;
  next_gain: [number, number][];
  due_on: string | null;
  missed: boolean;
}

export interface CountdownEating {
  allowance_id: number;
  direction: 'cap' | 'floor';
  period: string;
  unit: string;
  /** The verdict of the period that closed yesterday; `null` when none did. */
  yesterday: 'met' | 'breach' | 'short' | 'paused' | null;
  remaining: number;
  bound: number;
  breached: boolean;
}

export interface Countdown {
  today: string;
  goal: { id: number; name: string; area_id: number; target_date: string };
  checkpoint: { due_on: string; weight_target: number | null; strength_verdict: Verdict | null } | null;
  days_left: number;
  weight: {
    from_value: number;
    target_value: number;
    current_value: number;
    /** LVTM-0041: `current_value` is a weekly average. */
    current_week_start: string | null;
    current_source: 'completed_week' | 'week_so_far' | 'start';
    expected_today: number;
    /** Positive when the current reading is worse than the line. */
    behind_by: number;
    unit: string;
  } | null;
  habits: CountdownWeek[];
  /** `null` when no gym Habit serves the Goal. */
  gains_due: { through: string; lifts: CountdownLift[] } | null;
  eating: CountdownEating[];
  /** What the block absorbs from Today's commitments (147c D7). */
  habit_ids: number[];
  allowance_ids: number[];
  level: CountdownLevel;
}

export const countdownApi = {
  get: () => api.get<Countdown | null>('/countdown'),
  setSwitch: (goalId: number, on: boolean) =>
    api.patch<{ ok: true }>(`/entities/goal/${goalId}`, { countdown: on }),
};
