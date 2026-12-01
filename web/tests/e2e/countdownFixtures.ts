import type { Page } from '@playwright/test';
import { mockApi, type MockScenario } from './fixtures';

// Ticket 147c: a Dated Goal counting down, with its current Checkpoint, the
// gym Habit (3 a week) and the calorie Cap it absorbs on Today. The other
// Habit and gauge are not linked, so they stay in the commitments list.

export const COUNTDOWN_TODAY = new Date('2026-12-10T09:00:00');

const habit = (entity_id: number, name: string, cadence: 'day' | 'week', done: number, required: number) => ({
  entity_kind: 'habit', entity_id, name, area_id: 1, pinned: false, breached: false, paused: false,
  cadence, period_done: done, period_required: required, done_today: false, current_streak: 2,
  shields_held: 0, best_streak: 4, period_end: '2026-12-13', period_resets_on: '2026-12-14',
});

export const HABITS = {
  items: [habit(7, 'Gym', 'week', 1, 3), habit(8, 'Read', 'day', 0, 1)],
  empty: null,
};

const gauge = (allowance_id: number, name: string, unit: string, remaining: number, bound: number) => ({
  allowance_id, name, area_id: 1, direction: 'cap', period: 'day', unit, remaining, bound, buffer: 0,
  pace: null, breached: remaining < 0, paused: false, pinned: false,
});

export const GAUGES = {
  items: [gauge(1, 'Calories', 'CALORIES', 1450, 2100), gauge(2, 'Eating out', 'USD', 1500, 2000)],
  empty: null,
};

type Level = 'on_pace' | 'at_risk' | 'missed';

/** `GET /countdown` for one level: the figures move with it, so the block's
 * word and colour have something real behind them. */
export function countdownAt(level: Level) {
  const slack = { on_pace: 1, at_risk: 0, missed: -1 }[level];
  return {
    today: '2026-12-10',
    goal: { id: 2, name: 'Lean by spring', area_id: 1, target_date: '2027-04-30' },
    checkpoint: { due_on: '2026-12-31', weight_target: 2090, strength_verdict: 'in_progress' },
    days_left: 21,
    weight: {
      from_value: 2150, target_value: 2090, current_value: level === 'on_pace' ? 2126 : 2141,
      current_week_start: '2026-12-07', current_source: 'completed_week',
      expected_today: 2130, behind_by: level === 'on_pace' ? -4 : 11, unit: 'POUNDS',
    },
    habits: [{
      habit_id: 7, cadence: 'week', done: 1, required: 3, paused: false, period_end: '2026-12-13',
      days_left: 2 + slack, slack,
    }],
    gains_due: {
      through: '2026-12-13',
      // Soonest first, as `core.countdown_lines.gains_due` sorts them.
      lifts: level === 'on_pace' ? [] : [
        ...(level === 'missed' ? [{
          exercise_id: 4, name: 'Seated Cable Row', kind: 'weighted', bar: { load: 1200, reps: 10, on: '2026-11-20' },
          next_gain: [[1200, 11], [1300, 8]], due_on: '2026-12-08', missed: true,
        }] : []),
        { exercise_id: 3, name: 'Leg Press', kind: 'weighted', bar: { load: 2200, reps: 13, on: '2026-11-28' },
          next_gain: [[2200, 14], [2300, 11]], due_on: '2026-12-12', missed: false },
      ],
    },
    eating: [{
      allowance_id: 1, direction: 'cap', period: 'day', unit: 'CALORIES',
      yesterday: level === 'on_pace' ? 'met' : 'breach', remaining: 1450, bound: 2100, breached: false,
    }],
    habit_ids: [7],
    allowance_ids: [1],
    level,
  };
}

export async function mockCountdown(page: Page, level: Level | null, scenario: MockScenario = {}) {
  await page.clock.setFixedTime(COUNTDOWN_TODAY);
  await mockApi(page, {
    habitsToday: HABITS, gauges: GAUGES, countdown: level === null ? null : countdownAt(level), ...scenario,
  });
}
