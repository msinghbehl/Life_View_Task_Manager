import type { Page } from '@playwright/test';

/**
 * Playwright's own `page.route` interception stands in for the real API
 * (phase 6's nine widgets, plus this phase's documented `NOT_YET_ON_SERVER`
 * gap routes) -- chosen over `msw` for these full-page E2E specs because
 * route interception works at the browser network layer regardless of
 * Vite's dev-server proxy, with no service-worker-in-the-page wiring of
 * its own to keep in sync with `src/sw.ts`. `msw` stays installed and
 * available for a future component-level test seam.
 */

const empty = (message: string) => ({
  items: [],
  empty: { reason: 'empty-and-correct' as const, message },
});

export const AREAS = [
  { id: 1, name: 'Fitness', pinned: true },
  { id: 2, name: 'Financial', pinned: false },
  { id: 3, name: 'Work', pinned: false },
];

const WEEK_DATES = Array.from({ length: 7 }, (_, i) => `2026-08-${String(25 + i).padStart(2, '0')}`);
const weekOf = (states: string[]) => WEEK_DATES.map((date, i) => ({ date, state: states[i] }));

/** One summary row per fixture Area: a populated one, one with a Cap, and
 * an empty one -- the three shapes the hub row has to draw. */
export const DEFAULT_AREAS_SUMMARY = {
  items: [
    {
      area_id: 1, name: 'Fitness', counts: { goals: 3, habits: 4, allowances: 2 },
      highlights: [
        { kind: 'goal_progress', name: 'Body weight', percent: 53 },
        { kind: 'allowance_remaining', name: 'Calories', direction: 'cap', period: 'day', unit: 'CALORIES', remaining: 1650 },
      ],
      week: weekOf(['all_satisfied', 'all_satisfied', 'none_met', 'all_satisfied', 'partial', 'nothing_due', 'all_satisfied']),
      best_streak: { name: 'Log weight', days: 5 },
    },
    {
      area_id: 2, name: 'Financial', counts: { goals: 0, habits: 0, allowances: 1 },
      highlights: [
        { kind: 'allowance_remaining', name: 'Discretionary', direction: 'cap', period: 'week', unit: 'USD', remaining: 8580 },
      ],
      week: weekOf(Array(7).fill('all_satisfied')),
      best_streak: null,
    },
    {
      area_id: 3, name: 'Work', counts: { goals: 0, habits: 0, allowances: 0 },
      highlights: [], week: weekOf(Array(7).fill('nothing_due')), best_streak: null,
    },
  ],
};

export interface MockScenario {
  gauges?: unknown;
  habitsToday?: unknown;
  habits30d?: unknown;
  allowances30d?: unknown;
  dueToday?: unknown;
  openLoops?: unknown;
  unsorted?: unknown;
  queueCount?: unknown;
  unclassified?: unknown[];
  overdueGoals?: unknown[];
  goalProgress?: unknown;
  measureChart?: unknown;
  heatmap?: unknown;
  areaShare?: unknown;
  progressionBadge?: unknown;
  lostForgone?: unknown;
  forgoneDetail?: unknown;
  monthly?: unknown;
  dayFreeze?: unknown;
  dayEntries?: unknown;
  coachingNotes?: unknown[];
  areas?: unknown[];
  areasSummary?: unknown;
  /** `GET /goals/{id}/checkpoints`, keyed by Goal id (ticket 147b). */
  checkpoints?: Record<number, unknown>;
  /** `GET /countdown` (ticket 147c); `null`, no Countdown, by default. */
  countdown?: unknown;
  /** `GET /change-sets/pending` (ticket 167); `null`, nothing pending, by default. */
  changeSet?: unknown;
  /** `GET /change-sets/standing-facts` (ticket 169); none by default. */
  standingFacts?: unknown[];
  /** `GET /change-sets/reshapes` (ticket 170); none by default. */
  reshapes?: unknown[];
}

const DEFAULT_GAUGE_ITEM = {
  allowance_id: 1,
  name: 'Discretionary',
  area_id: 2,
  direction: 'cap',
  period: 'week',
  unit: 'USD',
  remaining: 4200,
  // Matches `pace`'s own 3/7 roughly, so the bar's fill (now computed
  // for real as `remaining / bound`, api_routes/widgets/gauges.py) looks
  // the same as it did when this mock stood in for the pre-fix guess.
  bound: 10000,
  // Ticket 69 -- the API always returns this field now (0 for every
  // Allowance except the one(s) a buffer is actually set on).
  buffer: 0,
  pace: { numerator: 3, denominator: 7 },
  breached: false,
  paused: false,
  pinned: false,
};

/** A gauge on the **day** cadence, in USD.
 *
 * ⚠️ Use this for any test that clicks a gauge row's `+`.
 * `DEFAULT_GAUGE_ITEM` is `period: 'week'`, and ticket 57's
 * `CommitmentsByPeriod` opens only the `day` group — so a default gauge
 * row sits inside a collapsed section and its button is not clickable.
 * That silently broke four `.gauge-row__add` tests across three spec
 * files when the cadence regrouping shipped. USD is also the only unit
 * here with decimal places, so it is the one where a scaling slip is
 * visible at all (ticket 72). */
export const DAY_USD_GAUGE = {
  items: [
    {
      ...DEFAULT_GAUGE_ITEM,
      name: 'Eating out spend',
      period: 'day',
      unit: 'USD',
    },
  ],
  empty: null,
};

const DEFAULT_HEATMAP_DAYS = Array.from({ length: 28 }, (_, i) => ({
  date: `2026-08-${String((i % 28) + 1).padStart(2, '0')}`,
  state: (['none', 'miss', 'part', 'met', 'shield', 'pause'] as const)[i % 6],
}));

/** Installs a full set of route mocks for one page-load scenario. Call
 * before `page.goto`. Every field defaults to a populated, "good day"
 * shape; pass `{}` overrides per test for empty/alert-zone/day-one
 * variants. */
/** Ticket 124 — two partial months, as a real install's first two would
 * be: the launch month starts mid-month, the current one runs to date.
 * ⚠️ `until` is 2026-10-20, so a test reading "to date" must pin the clock
 * there — the fixture cannot follow `new Date()` (the heatmap's month-
 * boundary failure, ticket 104). Each month's Area cells sum to it. */
export const MONTHLY_TODAY = '2026-10-20';
export const DEFAULT_MONTHLY = {
  since: '2026-09-07',
  until: MONTHLY_TODAY,
  months: [
    {
      month: '2026-09', since: '2026-09-07', until: '2026-09-30', partial: true,
      growth_xp: 410, lost_xp: -12, forgone_xp: 30,
      areas: [
        { area_id: 1, label: 'Fitness', growth_xp: 250, lost_xp: -12, forgone_xp: 30 },
        { area_id: 2, label: 'Career', growth_xp: 160, lost_xp: 0, forgone_xp: 0 },
      ],
    },
    {
      month: '2026-10', since: '2026-10-01', until: MONTHLY_TODAY, partial: true,
      growth_xp: 520, lost_xp: -40, forgone_xp: 55,
      areas: [
        { area_id: 1, label: 'Fitness', growth_xp: 300, lost_xp: -40, forgone_xp: 45 },
        { area_id: 3, label: 'Financial', growth_xp: 220, lost_xp: 0, forgone_xp: 10 },
      ],
    },
  ],
};

export async function mockApi(page: Page, scenario: MockScenario = {}) {
  await page.route('**/health', (route) => route.fulfill({ json: { status: 'ok' } }));

  // ⚠️ `**/areas` also matches the browser's own top-level navigation to
  // the app's `/areas` route (AreasHub) -- Playwright's `page.route`
  // intercepts document navigations too, not just `fetch`/XHR, so an
  // unguarded glob here would hijack `page.goto('/areas')` itself and
  // render the mocked JSON as the whole document instead of the SPA.
  // Only fulfill the real `GET /areas` data call.
  await page.route('**/areas', (route) => {
    const type = route.request().resourceType();
    if (type !== 'fetch' && type !== 'xhr') return route.continue();
    return route.fulfill({ json: scenario.areas ?? AREAS });
  });

  await page.route('**/areas/summary', (route) =>
    route.fulfill({ json: scenario.areasSummary ?? DEFAULT_AREAS_SUMMARY }),
  );

  await page.route('**/widgets/remaining-gauge*', (route) =>
    route.fulfill({
      json: scenario.gauges ?? { items: [DEFAULT_GAUGE_ITEM], empty: null },
    }),
  );

  await page.route('**/widgets/streak-panel*entity_kind=habit*window=today*', (route) =>
    route.fulfill({
      json: scenario.habitsToday ?? {
        items: [
          { entity_kind: 'habit', entity_id: 1, name: 'Gym', area_id: 1, pinned: false, breached: false, paused: false, current_streak: 12, shields_held: 1 },
        ],
        empty: null,
      },
    }),
  );

  await page.route('**/widgets/streak-panel*entity_kind=habit*window=30d*', (route) =>
    route.fulfill({
      json: scenario.habits30d ?? {
        items: [
          {
            entity_kind: 'habit',
            entity_id: 1,
            name: 'Gym',
            area_id: 1,
            pinned: false,
            breached: false,
            current_streak: 12,
            shields_held: 1,
            period_outcomes: ['met', 'met', 'shielded', 'met', 'failed', 'met'],
          },
        ],
        empty: null,
      },
    }),
  );

  await page.route('**/widgets/streak-panel*entity_kind=allowance*', (route) =>
    route.fulfill({ json: scenario.allowances30d ?? empty('No Allowances tracked yet.') }),
  );

  await page.route('**/widgets/filtered-list*window=today*', (route) =>
    route.fulfill({
      json: scenario.dueToday ?? {
        items: [{ id: 1, kind: 'task', body: 'Submit expense report', area_id: 3, status: 'open', due_date: '2026-08-31', created_at: '2026-08-01' }],
        empty: null,
      },
    }),
  );

  await page.route('**/widgets/filtered-list*window=dateless*', (route) =>
    route.fulfill({ json: scenario.openLoops ?? empty('No open loops.') }),
  );

  await page.route('**/widgets/filtered-list*status=unsorted*', (route) =>
    route.fulfill({ json: scenario.unsorted ?? empty('Nothing unsorted.') }),
  );

  await page.route('**/widgets/queue-count*', (route) =>
    route.fulfill({ json: scenario.queueCount ?? { count: 0, empty: { reason: 'empty-and-complete', message: 'Nothing unsorted.' } } }),
  );

  await page.route('**/unclassified*', (route) => route.fulfill({ json: scenario.unclassified ?? [] }));
  await page.route('**/change-sets/standing-facts', (route) => route.fulfill({ json: scenario.standingFacts ?? [] }));
  await page.route('**/change-sets/reshapes', (route) => route.fulfill({ json: scenario.reshapes ?? [] }));
  await page.route('**/change-sets/pending', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify(scenario.changeSet ?? null) }));
  // ⚠️ A URL predicate, not `**/countdown*`: that glob also matches Vite's
  // own module requests for `countdown.css` and `CountdownBlock.tsx`.
  await page.route((url) => url.pathname === '/countdown', (route) =>
    route.fulfill({ json: scenario.countdown ?? null }),
  );
  await page.route('**/goals/overdue*', (route) => route.fulfill({ json: scenario.overdueGoals ?? [] }));
  await page.route('**/goals/*/checkpoints*', (route) => {
    const goalId = Number(new URL(route.request().url()).pathname.split('/')[2]);
    const none = { goal_id: goalId, today: '2026-08-31', current_due_on: null, checkpoints: [] };
    return route.fulfill({ json: scenario.checkpoints?.[goalId] ?? none });
  });

  await page.route('**/widgets/goal-progress*', (route) =>
    route.fulfill({ json: scenario.goalProgress ?? empty('No Goals in this Area yet.') }),
  );
  await page.route('**/widgets/measure-chart*', (route) =>
    route.fulfill({ json: scenario.measureChart ?? empty('Nothing measured here yet.') }),
  );
  await page.route('**/widgets/heatmap*', (route) =>
    route.fulfill({ json: scenario.heatmap ?? { items: DEFAULT_HEATMAP_DAYS, empty: null } }),
  );
  await page.route('**/widgets/area-share*', (route) =>
    route.fulfill({
      json: scenario.areaShare ?? { applicable: true, area_id: 1, share: { numerator: 340, denominator: 1200 }, top_rival_area_id: 2, top_rival_share: { numerator: 500, denominator: 1200 } },
    }),
  );
  await page.route('**/widgets/progression-badge*', (route) =>
    route.fulfill({ json: scenario.progressionBadge ?? { level: 7 } }),
  );
  // ⚠️ Registered BEFORE lost-forgone: `**/economy/lost-forgone*` would
  // not match this path, but keeping the more specific route first makes
  // the pairing obvious to the next reader.
  // Logged entries for a day, for the gauge drawer (ticket 90).
  await page.route('**/entries?on=*', (route) =>
    route.fulfill({ json: scenario.dayEntries ?? [] }),
  );

  await page.route('**/days/*/freeze', (route) =>
    route.fulfill({
      json: scenario.dayFreeze ?? {
        day: '2026-09-18', frozen: false, reason: null, can_change: true,
      },
    }),
  );

  await page.route('**/economy/forgone-detail*', (route) =>
    route.fulfill({
      json: scenario.forgoneDetail ?? {
        since: '2026-08-01',
        until: '2026-08-31',
        forgone_xp: 60,
        items: [
          {
            entity_kind: 'allowance', entity_id: 4, name: 'Caffeine', area_id: 1,
            on: '2026-08-31', xp: 60, units: 1,
            period_start: '2026-08-25', period_end: '2026-08-31',
            headline: 'Logged 2 against a cap of 1.17.',
            note: 'The bound changed mid-period (1 for 5d, 2 for 1d), so this period was judged against the day-weighted blend of 1.17 — not the latest value.',
          },
        ],
      },
    }),
  );

  await page.route('**/economy/monthly*', (route) =>
    route.fulfill({ json: scenario.monthly ?? DEFAULT_MONTHLY }),
  );
  await page.route('**/economy/lost-forgone*', (route) =>
    route.fulfill({ json: scenario.lostForgone ?? { since: '2026-08-01', until: '2026-08-31', lost_xp: 15, forgone_xp: 60 } }),
  );
  await page.route('**/coaching-notes*', (route) => route.fulfill({ json: scenario.coachingNotes ?? [] }));

  // Every write route this phase documents as NOT_YET_ON_SERVER --
  // fulfilled here so the UI's own "couldn't save" path is never
  // exercised by accident in an unrelated test.
  await page.route('**/entities', (route) => route.fulfill({ json: { id: 999 } }));
  await page.route('**/entries', (route) => route.fulfill({ json: { id: 999 } }));
  await page.route('**/*/versions', (route) =>
    route.fulfill({ json: route.request().method() === 'GET' ? [] : { effective_from: '2026-09-01' } }),
  );
  await page.route('**/sweep/preview', (route) =>
    route.fulfill({
      json: {
        batch_id: 'batch-1',
        // ⚠️ Windowed, never a lifetime total (LVTM-0012) -- the UI must
        // render `since` beside every figure below.
        since: '2026-08-06',
        total_items: 6,
        total_xp: 42,
        // Item counts match `count`, so per-item selection totals add up:
        // selection is opt-IN per row, so a group's checkbox ticks exactly
        // the rows listed under it.
        groups: [
          { from_area_id: 3, from_area_name: 'Work', to_area_id: 1, to_area_name: 'Fitness', count: 4, xp: 30, items: [
            { id: 1, name: 'Morning run', xp: 8 },
            { id: 2, name: 'Finish homework for class', xp: 7 },
            { id: 3, name: 'Workout at the gym', xp: 9 },
            { id: 4, name: 'Pay off my network bill', xp: 6 },
          ] },
          { from_area_id: 2, from_area_name: 'Financial', to_area_id: 1, to_area_name: 'Fitness', count: 2, xp: 12, items: [
            { id: 5, name: 'Gym membership', xp: 12 },
            { id: 6, name: 'Protein powder', xp: 0 },
          ] },
        ],
      },
    }),
  );
  await page.route('**/sweep/apply', (route) => route.fulfill({ json: { moved: 6, xp: 42 } }));
  // ⚠️ Same navigation-hijack hazard as `**/areas` above: the app's own
  // `/curate/motivation` route ends in "/motivation" too.
  await page.route('**/motivation', (route) => {
    const type = route.request().resourceType();
    if (type !== 'fetch' && type !== 'xhr') return route.continue();
    return route.fulfill({
      json: [
        { id: 1, kind: 'quote', text: 'Discipline is choosing what you want most.', tags: ['grit'], shown_count: 4, last_shown_on: '2026-08-20', retired: false },
        { id: 2, kind: 'clip', clip_type: 'video', tags: ['pep-talk'], shown_count: 1, last_shown_on: null, retired: false, telegram_message_link: 'https://t.me/c/1/1' },
      ],
    });
  });
}

export async function setTheme(page: Page, theme: 'light' | 'dark') {
  await page.evaluate((t) => {
    document.documentElement.setAttribute('data-theme', t);
    localStorage.setItem('lvtm-theme', t);
  }, theme);
}

export const BREAKPOINTS = [
  { name: '320', width: 320, height: 720 },
  { name: '768', width: 768, height: 1024 },
  { name: '1024', width: 1024, height: 800 },
  { name: '1440', width: 1440, height: 900 },
];
