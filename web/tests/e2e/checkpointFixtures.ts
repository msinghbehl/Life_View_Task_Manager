import type { Page } from '@playwright/test';
import { GOALS, MEASURES, mockFitness } from './areaFixtures';

/** Ticket 147b: a Fitness page with one Goal to plan (open-ended, no measure)
 * and one already planned (Dated, 215.0 -> 185.0 lb by Apr 30), read on
 * 2027-01-16. December's weight was missed, its strength met; January is the
 * current month; February to April are still to come. Scaled ints: 215.0 lb
 * is 2150, 100 lb is 1000. */

export const TODAY = '2027-01-16';
export const PLAN_TODAY = new Date('2026-12-01T12:00:00-08:00');

const rd = (id: number, occurred_on: string, amount: number) => ({ id, occurred_on, amount, note: null });

const linked = { habits: [], allowances: [], tasks: [] };
const TO_PLAN = {
  goal_id: 4, name: 'Get stronger', area_id: 1, kind: 'open_ended', status: 'active', pinned: false, countdown: false,
  rung: 'plain', fraction: null, linked,
};
const PLANNED = { ...TO_PLAN, goal_id: 5, name: 'Lean by spring', kind: 'dated', rung: 'measure' };

const PLANNED_MEASURE = {
  goal_id: 5, name: 'Lean by spring', unit: 'POUNDS', measure_kind: 'level', start_value: 2150,
  target_value: 1850, current_value: 2070, progress: { numerator: 80, denominator: 300 },
  current_week_start: '2027-01-11', current_source: 'completed_week', week_so_far: { value: 2070, count: 1 },
  weekly: [{ week_start: '2026-11-30', value: 2150, count: 1 }, { week_start: '2026-12-14', value: 2110, count: 1 }, { week_start: '2026-12-21', value: 2095, count: 1 }, { week_start: '2027-01-11', value: 2070, count: 1 }],
  readings: [rd(301, '2026-12-01', 2150), rd(302, '2026-12-15', 2110), rd(303, '2026-12-31', 2095), rd(304, '2027-01-16', 2070)],
  pinned: false, area_id: 1, note: null,
};

const base = (id: number, kind: 'weight' | 'strength', due_on: string, window_start: string, verdict: string) => ({
  id, kind, due_on, window_start, verdict, current: due_on === '2027-01-31', editable: kind === 'weight' && due_on >= TODAY,
});
const weight = (id: number, due_on: string, start: string, target: number, from: number, extra: object) => ({
  ...base(id, 'weight', due_on, start, 'in_progress'), target_value: target, start_target: from,
  current_value: 2070, closing_value: null, closing_week_start: null,
  current_week_start: '2027-01-11', current_source: 'completed_week', expected_today: target, behind_by: 2070 - target, ...extra,
});
const lift = (exercise_id: number, name: string, extra: object) => ({
  exercise_id, name, kind: 'weighted', bar: { load: 1200, reps: 12, on: '2027-01-09' }, last_gain_on: '2027-01-09',
  gain_due_on: '2027-01-23', missed: false, next_gain: [[1200, 13], [1400, 7], [1600, 3], [1800, 3]], missed_on: [],
  window_missed: false, ...extra,
});
// A lift's window due date is its own, as long as that is at least Jan 15.
const lifted = (l: ReturnType<typeof lift>) => ({ ...l, window_due_on: l.gain_due_on < '2027-01-15' ? '2027-01-15' : l.gain_due_on });
const strength = (id: number, due_on: string, start: string, verdict: string, exercises: object[]) => ({
  ...base(id, 'strength', due_on, start, verdict), exercises,
});

const JANUARY_LIFTS = [
  lift(1, 'Front squat', { gain_due_on: '2027-01-19', last_gain_on: '2027-01-05' }),
  lift(2, 'Bench press', { bar: { load: 450, reps: 10, on: '2027-01-12' }, next_gain: [[450, 11], [500, 7]], gain_due_on: '2027-01-26' }),
  lift(3, 'Pull-up', { kind: 'bodyweight', bar: { load: 0, reps: 6, on: '2027-01-12' }, next_gain: [[0, 7]], gain_due_on: '2027-01-21' }),
  lift(4, 'Plank', { kind: 'timed', bar: { load: 0, reps: 45, on: '2027-01-12' }, next_gain: [[0, 46]], gain_due_on: '2027-01-28' }),
];

export const PLANNED_CHECKPOINTS = {
  goal_id: 5,
  today: TODAY,
  current_due_on: '2027-01-31',
  checkpoints: [
    weight(1, '2026-12-31', '2026-12-01', 2090, 2150, { verdict: 'missed', closing_value: 2095, closing_week_start: '2026-12-21', current: false, editable: false }),
    strength(2, '2026-12-31', '2026-12-01', 'met', []),
    weight(3, '2027-01-31', '2026-12-31', 2030, 2090, { expected_today: 2061, behind_by: 9 }),
    strength(4, '2027-01-31', '2027-01-01', 'in_progress', JANUARY_LIFTS.map(lifted)),
    weight(5, '2027-02-28', '2027-01-31', 1970, 2030, {}),
    strength(6, '2027-02-28', '2027-02-01', 'in_progress', []),
    weight(7, '2027-03-31', '2027-02-28', 1910, 1970, {}),
    strength(8, '2027-03-31', '2027-03-01', 'in_progress', []),
    weight(9, '2027-04-30', '2027-03-31', 1850, 1910, {}),
    strength(10, '2027-04-30', '2027-04-01', 'in_progress', []),
  ],
};

export async function mockCheckpoints(page: Page) {
  await mockFitness(page, {
    goals: { items: [...GOALS.items, TO_PLAN, PLANNED], empty: null },
    measures: { items: [...MEASURES.items, PLANNED_MEASURE], empty: null },
  });
  await page.route('**/goals/5/checkpoints*', (route) => route.fulfill({ json: PLANNED_CHECKPOINTS }));
}
