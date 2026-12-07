import type { Page } from '@playwright/test';
import { mockApi } from './fixtures';

/** Hand-checkable Fitness data for the Area page redesign. Amounts are
 * scaled integers (POUNDS has 1 place, MINUTES/CALORIES/GRAMS none). */
const rd = (id: number, occurred_on: string, amount: number) => ({ id, occurred_on, amount, note: null });

export const WEIGHT_READINGS = [
  rd(1, '2026-08-02', 1898), rd(2, '2026-08-04', 1891), rd(3, '2026-08-06', 1885),
  rd(4, '2026-08-08', 1880), rd(5, '2026-08-10', 1872),
  // 13-day gap, then two weigh-ins on one day: 182.8 then 182.1.
  rd(6, '2026-08-23', 1840), rd(7, '2026-08-25', 1828), rd(8, '2026-08-25', 1821),
];

const RUN_AMOUNTS = [30, 45, 20, 60, 35, 40, 50, 25, 45, 55, 30, 40, 60, 35, 50, 60, 20];
export const RUN_READINGS = RUN_AMOUNTS.map((a, i) => rd(100 + i, `2026-08-${String(2 + i).padStart(2, '0')}`, a));

const wk = (week_start: string, value: number, count: number) => ({ week_start, value, count });
/** LVTM-0041, with today Wed 2026-08-26: a level Goal's headline is the last completed week's average. */
const noWeekly = { current_week_start: null, current_source: null, week_so_far: null, weekly: [] };
const measure = (o: object) => ({ pinned: false, area_id: 1, note: null, ...noWeekly, ...o });

export const MEASURES = {
  items: [
    measure({
      goal_id: 1, name: 'Body weight', unit: 'POUNDS', measure_kind: 'level', start_value: 1900,
      target_value: 1750, current_value: 1840, progress: { numerator: 60, denominator: 150 },
      readings: WEIGHT_READINGS,
      current_week_start: '2026-08-17', current_source: 'completed_week', week_so_far: { value: 1825, count: 2 },
      weekly: [wk('2026-07-27', 1898, 1), wk('2026-08-03', 1885, 3), wk('2026-08-10', 1872, 1), wk('2026-08-17', 1840, 1), wk('2026-08-24', 1825, 2)],
    }),
    measure({
      goal_id: 2, name: 'Bench 225', unit: 'POUNDS', measure_kind: 'level', start_value: 1850,
      target_value: 2250, current_value: 2000, progress: { numerator: 150, denominator: 400 },
      readings: [rd(20, '2026-08-03', 1900), rd(21, '2026-08-17', 2000), rd(22, '2026-08-24', 2100)],
      current_week_start: '2026-08-17', current_source: 'completed_week', week_so_far: { value: 2100, count: 1 },
      weekly: [wk('2026-08-03', 1900, 1), wk('2026-08-17', 2000, 1), wk('2026-08-24', 2100, 1)],
    }),
    measure({
      goal_id: 3, name: 'Run 600 minutes', unit: 'MINUTES', measure_kind: 'sum', start_value: 0,
      target_value: 600, current_value: 700, progress: { numerator: 700, denominator: 600 },
      readings: RUN_READINGS,
    }),
  ],
  empty: null,
};

const goal = (goal_id: number, name: string, linked: object) => ({
  goal_id, name, area_id: 1, kind: 'open_ended', status: 'active', pinned: false, countdown: false,
  rung: 'measure', fraction: null, linked: { habits: [], allowances: [], tasks: [], ...linked },
});

export const GOALS = {
  items: [
    goal(1, 'Body weight', { habits: [{ id: 11, name: 'Log weight', home_area_id: 1, badged_home_area: false }], allowances: [{ id: 21, name: 'Calories', home_area_id: 1, badged_home_area: false }] }),
    goal(2, 'Bench 225', { habits: [{ id: 12, name: 'Gym', home_area_id: 1, badged_home_area: false }] }),
    goal(3, 'Run 600 minutes', {}),
  ],
  empty: null,
};

const habit = (entity_id: number, name: string, extra: object) => ({
  entity_kind: 'habit', entity_id, name, area_id: 1, pinned: false, breached: false, paused: false, ...extra,
});
const OUTCOMES = ['met', 'failed', 'met', 'met', 'failed', 'met', 'met', 'paused', 'met', 'met'];

const HABITS_30D = [
  habit(11, 'Log weight', { period_outcomes: OUTCOMES }),
  habit(12, 'Gym', { period_outcomes: OUTCOMES }),
  habit(13, 'Stretch 10 min', { period_outcomes: OUTCOMES }),
];
const HABITS_NOW = [
  habit(11, 'Log weight', { current_streak: 5, cadence: 'day', period_done: 1, period_required: 1 }),
  habit(12, 'Gym', { current_streak: 0, cadence: 'week', period_done: 1, period_required: 3 }),
  habit(13, 'Stretch 10 min', { current_streak: 12, cadence: 'day', period_done: 1, period_required: 1 }),
];
const gauge = (allowance_id: number, name: string, extra: object) => ({
  area_id: 1, buffer: 0, pace: null, breached: false, paused: false, pinned: false, allowance_id, name, ...extra,
});
const GAUGES = [
  gauge(21, 'Calories', { direction: 'cap', period: 'day', unit: 'CALORIES', remaining: 1650, bound: 2200 }),
  gauge(23, 'Discretionary spending', { direction: 'cap', period: 'week', unit: 'USD', remaining: 123456, bound: 200000 }),
  gauge(22, 'Protein', { direction: 'floor', period: 'day', unit: 'GRAMS', remaining: 60, bound: 140 }),
];
const ALLOWANCES_30D = GAUGES.map((g) => ({
  entity_kind: 'allowance', entity_id: g.allowance_id, name: g.name, area_id: 1, pinned: false,
  breached: false, paused: false, period_outcomes: OUTCOMES,
}));

const LINKED_HABITS = new Set([11, 12]);
const LINKED_ALLOWANCES = new Set([21]);

/** Scope-aware routes, mirroring the server: an Area-scoped read leaves out
 * what a Goal absorbed (LVTM-0019); an all-Areas read keeps everything. */
export async function mockFitness(page: Page, over: { measures?: unknown; goals?: unknown } = {}) {
  await mockApi(page, { measureChart: over.measures ?? MEASURES, goalProgress: over.goals ?? GOALS });
  const everywhere = (url: string) => new URL(url).searchParams.get('all_areas') === 'true';
  const env = (items: unknown[]) => ({ items, empty: null });
  await page.route('**/widgets/streak-panel*', (route) => {
    const u = new URL(route.request().url());
    const kind = u.searchParams.get('entity_kind');
    const now = u.searchParams.get('window') === 'today';
    if (kind === 'allowance') return route.fulfill({ json: env(everywhere(u.href) ? ALLOWANCES_30D : ALLOWANCES_30D.filter((a) => !LINKED_ALLOWANCES.has(a.entity_id))) });
    const all = now ? HABITS_NOW : HABITS_30D;
    return route.fulfill({ json: env(everywhere(u.href) ? all : all.filter((h) => !LINKED_HABITS.has(h.entity_id))) });
  });
  await page.route('**/widgets/remaining-gauge*', (route) =>
    route.fulfill({ json: env(everywhere(route.request().url()) ? GAUGES : GAUGES.filter((g) => !LINKED_ALLOWANCES.has(g.allowance_id))) }),
  );
  // The Goal block's link sheet lists every open Task across Areas. Nothing here has one, and a
  // spec that wants Tasks registers its own route after this one (route.fallback reaches it).
  await page.route('**/widgets/filtered-list*', (route) => {
    const u = new URL(route.request().url());
    if (u.searchParams.get('status') !== 'Open' || u.searchParams.get('window') !== 'all' || !everywhere(u.href)) return route.fallback();
    return route.fulfill({ json: env([]) });
  });
}
