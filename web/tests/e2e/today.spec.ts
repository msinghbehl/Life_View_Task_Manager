import { test, expect } from '@playwright/test';
import { mockApi, DAY_USD_GAUGE } from './fixtures';

/**
 * Today's invariants (ticket 28's own testing decisions): fixed section
 * order that never reorders, no range control anywhere, nothing
 * truncates however long a list runs, and the alert zone is truly
 * absent -- not rendered empty -- on a good day.
 */

/** ⚠️ Ticket 57 regrouped `Today` by **cadence** rather than by entity
 * type, so the old order — `What's left · Habits · Due today · Open
 * loops` — no longer exists: habits, gauges and tasks now sit together
 * inside `Today` / `This week` / `This month`, and `Open loops` is
 * labelled `Anytime`. The invariant itself is unchanged (LVTM-0020: one
 * fixed order, no range control); only the names moved.
 *
 * An empty cadence group renders no section, so only the groups the
 * fixture actually populates appear. */
const SECTION_ORDER = ['Today', 'This week', 'Anytime'];

/** The old test read `h2 > span:first-child`, which now picks up the
 * collapse caret (`▾`/`▸`) instead of the label — it returned
 * `['▾','▸','Anytime']` and compared that against prose. Read the
 * heading's full text and strip the caret and the `n/n done` counter. */
const sectionLabels = (page: import('@playwright/test').Page) =>
  page.$$eval('h2.eyebrow', (nodes) =>
    nodes.map((n) =>
      (n.textContent ?? '')
        .replace(/[▾▸]/g, '')
        .replace(/\d+\/\d+\s*done/, '')
        .replace(/\s+/g, ' ')
        .trim()
        // `Anytime` carries a bare count rather than `n/n done`.
        .replace(/\s*\d+$/, '')
        .trim(),
    ),
  );

test('section order is fixed regardless of data state', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await expect(page.locator('h2.eyebrow').first()).toBeVisible();
  expect(await sectionLabels(page)).toEqual(SECTION_ORDER);
});

test('order is unchanged on an alert-zone day', async ({ page }) => {
  await mockApi(page, {
    unclassified: [{ id: 1, raw_text: 'held text', captured_at: '2026-08-30' }],
    overdueGoals: [{ goal_id: 1, name: 'Overdue goal', area_id: 1, days_overdue: 5, slips_exhausted: false }],
  });
  await page.goto('/');
  await expect(page.locator('h2.eyebrow').first()).toBeVisible();
  expect(await sectionLabels(page)).toEqual(SECTION_ORDER);
});

test('Today has no range/window control', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await expect(page.locator('.window-scroll')).toHaveCount(0);
  await expect(page.getByRole('radiogroup', { name: /growth window/i })).toHaveCount(0);
});

test('alert zone is absent (not empty) on a good day', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await expect(page.getByTestId('alert-zone')).toHaveCount(0);
});

test('alert zone is uncapped -- every overdue Goal renders, never a +N more', async ({ page }) => {
  const manyOverdue = Array.from({ length: 12 }, (_, i) => ({
    goal_id: i + 1,
    name: `Overdue goal ${i + 1}`,
    area_id: 1,
    days_overdue: i + 1,
    slips_exhausted: i % 3 === 0,
  }));
  await mockApi(page, { overdueGoals: manyOverdue });
  await page.goto('/');
  await expect(page.getByTestId('alert-zone').locator('li')).toHaveCount(12);
  await expect(page.getByText(/\+\d+ more/i)).toHaveCount(0);
});

test('due-today list truncates nothing with a large dataset', async ({ page }) => {
  // ⚠️ Tasks due today live in the `Today` CADENCE group now (ticket 57),
  // not in a separate `DueTodaySection` — `#due-today-heading` is no
  // longer rendered on this page at all, so the old locator matched zero
  // rows and the assertion `toHaveCount(40)` became unfalsifiable in the
  // useful direction: it could only fail, never catch a truncation.
  // `kind` is `'Task'` (the DB's own casing, `item_live.kind`), not
  // `'task'` — lowercase made every row non-completable, which is how a
  // whole class of checkbox behaviour went untested.
  const manyTasks = {
    items: Array.from({ length: 40 }, (_, i) => ({
      id: i + 1,
      kind: 'Task',
      body: `Task number ${i + 1}`,
      area_id: 1,
      status: 'Open',
      due_date: '2026-08-31',
      created_at: '2026-08-01',
    })),
    empty: null,
  };
  await mockApi(page, { dueToday: manyTasks });
  await page.goto('/');
  const daySection = page.locator('section', { has: page.locator('#period-day') });
  await expect(daySection.locator('.task-row')).toHaveCount(40);
  await expect(page.getByText(/\+\d+ more/i)).toHaveCount(0);
  // Every one is a real Task, so every one carries a working checkbox —
  // LVTM-0021 is about outstanding obligations staying actionable, not
  // merely visible.
  await expect(daySection.locator('.task-row button.task-check')).toHaveCount(40);
});

test('inbox row reads as a drained-queue win when clear', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await expect(page.locator('.inbox-row--clear')).toBeVisible();
  await expect(page.locator('.inbox-row--clear')).toContainText('Inbox clear');
});

test('ticking a Task updates the row in place, with no manual reload', async ({ page }) => {
  // Regression (ticket 73): `TaskRow` invalidated `['widget']`, which
  // matched no list query — the task lists are `['filtered-list', ...]`
  // (hooks/useWidgets.ts). So `POST /items/{id}/complete` succeeded, React
  // Query kept serving the stale cached list, and the row stayed unticked
  // until the user reloaded. The write was never lost; it just looked it.
  //
  // ⚠️ The mock must CHANGE between the two fetches, or this test passes
  // against a UI that never refetches at all: the second response is what
  // a refetch would really return, so a missing invalidation leaves the
  // first (open) response on screen and the assertion fails.
  const task = (status: string, completed_on: string | null) => ({
    items: [
      {
        id: 7,
        kind: 'Task',
        body: 'run the dishwasher',
        area_id: 1,
        status,
        due_date: '2026-08-31',
        created_at: '2026-08-01',
        completed_on,
      },
    ],
    empty: null,
  });

  let fetches = 0;
  await mockApi(page, { dueToday: task('Open', null) });
  // Registered AFTER mockApi so it wins for this URL (last route added
  // takes precedence in Playwright).
  await page.route('**/widgets/filtered-list*window=today*', (route) => {
    fetches += 1;
    route.fulfill({ json: fetches === 1 ? task('Open', null) : task('Done', '2026-09-12') });
  });
  await page.route('**/items/7/complete', (route) => route.fulfill({ json: { ok: true } }));

  await page.goto('/');
  const row = page.locator('.task-row', { hasText: 'run the dishwasher' });
  await expect(row).toHaveAttribute('data-done', 'no');

  await row.locator('.task-check').click();

  // No page.reload() anywhere — that is the whole point of the test.
  await expect(row).toHaveAttribute('data-done', 'yes');
  expect(fetches).toBeGreaterThan(1); // the list really was refetched
});

test('a Note offers delete instead of a checkbox, and it takes two taps', async ({ page }) => {
  // Ticket 75: a Note renders in `Anytime` by design and never reaches
  // Done, so it carries no checkbox (ticket 50). Until now it carried no
  // other control either, making it a dead end on every web surface —
  // `DELETE /items/{id}` did not exist at all.
  const note = {
    items: [
      { id: 6, kind: 'Note', body: 'Bought a walking pad.', area_id: 1, status: 'Open', due_date: null, created_at: '2026-09-07' },
    ],
    empty: null,
  };
  let deleted = false;
  await mockApi(page, { openLoops: note });
  await page.route('**/widgets/filtered-list*window=dateless*', (route) =>
    route.fulfill({ json: deleted ? { items: [], empty: { reason: 'empty-and-correct', message: 'No open loops.' } } : note }),
  );
  await page.route('**/items/6', (route) => {
    deleted = true;
    route.fulfill({ status: 204, body: '' });
  });

  await page.goto('/');
  const row = page.locator('.task-row', { hasText: 'Bought a walking pad.' });

  // A Note gets no completion control -- the blank slot, not a button.
  await expect(row.locator('button.task-check')).toHaveCount(0);
  await expect(row.locator('.task-check--none')).toHaveCount(1);

  // ⚠️ One tap must NOT delete. Asserting only the end state would pass
  // for a one-tap control, which is the thing being prevented.
  await row.getByRole('button', { name: /delete "Bought a walking pad\./i }).click();
  expect(deleted).toBe(false);
  await expect(row.getByRole('button', { name: /^Cancel$/ })).toBeVisible();

  // Cancel really cancels, and leaves the row usable again.
  await row.getByRole('button', { name: /^Cancel$/ }).click();
  expect(deleted).toBe(false);
  await expect(row.getByRole('button', { name: /delete "Bought a walking pad\./i })).toBeVisible();

  // Arm and confirm.
  await row.getByRole('button', { name: /delete "Bought a walking pad\./i }).click();
  await row.getByRole('button', { name: /^Delete$/ }).click();

  // The row leaves the list with no manual reload -- the same
  // invalidation contract ticket 73 fixed for completion.
  await expect(page.locator('.task-row', { hasText: 'Bought a walking pad.' })).toHaveCount(0);
  expect(deleted).toBe(true);
});

test('a Task keeps its checkbox and is not offered a delete control', async ({ page }) => {
  // The control is scoped to rows with no competing action. A Task has a
  // checkbox, and a destructive control beside it on a phone invites the
  // mis-tap -- so this asserts the scoping deliberately rather than
  // leaving it as an accident of the markup.
  const task = {
    items: [
      { id: 7, kind: 'Task', body: 'run the dishwasher', area_id: 1, status: 'Open', due_date: null, created_at: '2026-09-07' },
    ],
    empty: null,
  };
  await mockApi(page, { openLoops: task });
  await page.goto('/');
  const row = page.locator('.task-row', { hasText: 'run the dishwasher' });
  await expect(row.locator('button.task-check')).toHaveCount(1);
  await expect(row.locator('.row-del')).toHaveCount(0);
});

test.describe('the cached-data banner (ticket 80)', () => {
  // Reported as "my iPhone shows a previous view while my Mac is current".
  // `Today` renders no OfflineGate by design -- that covers Growth and
  // Area pages -- so a cached Today was pixel-identical to a live one.

  test('a live page says nothing at all', async ({ page }) => {
    // ⚠️ The over-correction guard. A banner that is always present is
    // worse than none: it trains you to ignore the one case it exists for.
    await mockApi(page);
    await page.goto('/');
    await expect(page.getByTestId('today-page')).toBeVisible();
    await expect(page.locator('.stale-banner')).toHaveCount(0);
  });

  test('a service-worker-served response is labelled, with its age', async ({ page }) => {
    // The service worker stamps `x-lv-from-cache` with the date the copy
    // was originally fetched; this stands in for that worker, which
    // Playwright cannot easily install per-test.
    const twoHoursAgo = new Date(Date.now() - 2 * 60 * 60 * 1000).toUTCString();
    await mockApi(page);
    await page.route('**/widgets/queue-count*', (route) =>
      route.fulfill({
        json: { count: 0, empty: null },
        headers: { 'x-lv-from-cache': twoHoursAgo },
      }),
    );
    await page.goto('/');
    const banner = page.locator('.stale-banner');
    await expect(banner).toBeVisible();
    await expect(banner).toContainText(/2 hr ago/);
    // ⚠️ Names Tailscale, because that is the one-toggle fix (LVTM-0005).
    await expect(banner).toContainText(/Tailscale/i);
    await expect(banner.getByRole('button', { name: /retry/i })).toBeVisible();
  });

  test('it is not styled as an error', async ({ page }) => {
    // LVTM-0028 reserves `--bad` for breaches and the alert zone; losing
    // Tailscale is routine, not a failure to be alarmed by.
    await mockApi(page);
    await page.route('**/widgets/queue-count*', (route) =>
      route.fulfill({ json: { count: 0, empty: null }, headers: { 'x-lv-from-cache': '1' } }),
    );
    await page.goto('/');
    await expect(page.locator('.stale-banner')).toBeVisible();
    await expect(page.getByTestId('alert-zone')).toHaveCount(0);
    const role = await page.locator('.stale-banner').getAttribute('role');
    expect(role).toBe('status'); // not "alert"
  });
});

test.describe('freezing a day (ticket 83)', () => {
  test('an ordinary day offers the control and no banner', async ({ page }) => {
    await mockApi(page);
    await page.goto('/');
    await expect(page.getByRole('button', { name: /freeze today/i })).toBeVisible();
    await expect(page.locator('.freeze-banner')).toHaveCount(0);
  });

  test('a frozen day says so, and says logging still earns', async ({ page }) => {
    // ⚠️ The banner exists because a frozen day otherwise looks almost
    // identical to a normal one -- the single difference is that nothing
    // is OWED, which is invisible until the day closes.
    await mockApi(page, {
      dayFreeze: { day: '2026-09-18', frozen: true, reason: 'flying all day', can_change: true },
    });
    await page.goto('/');
    const banner = page.locator('.freeze-banner');
    await expect(banner).toBeVisible();
    await expect(banner).toContainText(/stops being due/i);
    await expect(banner).toContainText(/still counts and still earns/i);
    // ⚠️ The one thing a user would reasonably assume and be wrong about,
    // and the question they actually asked of the button (ticket 87).
    await expect(banner).toContainText(/tasks are not affected/i);
    await expect(banner).toContainText('flying all day');
    await expect(page.getByRole('button', { name: /freeze today/i })).toHaveCount(0);
  });

  test('a day that can no longer change offers nothing', async ({ page }) => {
    // Freezing a closed day is a Correction (LVTM-0025), not a greyed-out
    // version of this control -- so it vanishes rather than disabling.
    await mockApi(page, {
      dayFreeze: { day: '2026-09-17', frozen: false, reason: null, can_change: false },
    });
    await page.goto('/');
    await expect(page.getByRole('button', { name: /freeze today/i })).toHaveCount(0);
    await expect(page.locator('.freeze-banner')).toHaveCount(0);
  });

  test('it is not styled as an alert', async ({ page }) => {
    // A rest day is a chosen state, not a failure or an outstanding
    // obligation (LVTM-0021/LVTM-0028).
    await mockApi(page, {
      dayFreeze: { day: '2026-09-18', frozen: true, reason: null, can_change: true },
    });
    await page.goto('/');
    await expect(page.locator('.freeze-banner')).toHaveAttribute('role', 'status');
    await expect(page.getByTestId('alert-zone')).toHaveCount(0);
  });
});

test.describe('a paused commitment says so (ticket 87)', () => {
  const pausedGauge = {
    items: [
      { allowance_id: 13, name: 'Protein', area_id: 1, direction: 'floor', period: 'day',
        unit: 'GRAMS', remaining: 0, bound: 150, pace: null, breached: false, paused: true, pinned: false },
      { allowance_id: 1, name: 'Calories', area_id: 1, direction: 'cap', period: 'day',
        unit: 'CALORIES', remaining: 400, bound: 2500, pace: null, breached: false, paused: false, pinned: false },
    ],
    empty: null,
  };

  test('the paused row is labelled and the others are not', async ({ page }) => {
    await mockApi(page, { gauges: pausedGauge });
    await page.goto('/');
    const protein = page.locator('.gauge-row', { hasText: 'Protein' });
    const calories = page.locator('.gauge-row', { hasText: 'Calories' });
    // The word is now "Resting today" with a snowflake (streak redesign).
    await expect(protein.locator('.row-resting')).toHaveText(/Resting today/i);
    await expect(calories.locator('.row-resting')).toHaveCount(0);
  });

  test('it is a word, not colour alone', async ({ page }) => {
    // ⚠️ The six heatmap states are encoded by SHAPE because colour alone
    // does not survive a re-skin or a colour-blind reader (LVTM-0022);
    // a row deserves the same, so the state must be readable as text.
    await mockApi(page, { gauges: pausedGauge });
    await page.goto('/');
    await expect(page.locator('.gauge-row[data-paused="yes"]')).toContainText(/Resting today/i);
  });

  test('a paused row leaves the "ok" denominator', async ({ page }) => {
    // ⚠️ A counter that still includes what you have explicitly set aside
    // can never reach its own total, so the page would read as permanently
    // unfinished on a day you chose to rest.
    await mockApi(page, { gauges: pausedGauge });
    await page.goto('/');
    const allowances = page.locator('.subhead', { hasText: 'Allowances' });
    await expect(allowances).toContainText('1/1 ok');
  });

  test('nothing is labelled when nothing is paused', async ({ page }) => {
    await mockApi(page);
    await page.goto('/');
    await expect(page.locator('.gauge-row__paused')).toHaveCount(0);
    await expect(page.locator('.row-paused')).toHaveCount(0);
  });
});

test.describe('ticking a Habit and taking back an Entry (ticket 90)', () => {
  const habitsWithOneDone = {
    items: [
      { entity_kind: 'habit', entity_id: 1, name: 'Bath', area_id: 1, pinned: false,
        breached: false, paused: false, cadence: 'day', period_done: 0, period_required: 1,
        current_streak: 3, shields_held: 0 },
      { entity_kind: 'habit', entity_id: 2, name: 'Read', area_id: 1, pinned: false,
        breached: false, paused: false, cadence: 'day', period_done: 1, period_required: 1,
        current_streak: 9, shields_held: 0 },
    ],
    empty: null,
  };

  test('an unfinished Habit offers a tick, a finished one offers an un-tick', async ({ page }) => {
    await mockApi(page, { habitsToday: habitsWithOneDone });
    await page.goto('/');
    await expect(page.getByRole('button', { name: /^Mark "Bath" done$/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /^Un-mark "Read" done$/ })).toBeVisible();
  });

  test('ticking posts a completion for today', async ({ page }) => {
    // ⚠️ Asserted on the REQUEST. A mocked response accepts anything, so
    // only the outgoing call proves the right habit and day were sent.
    let body: Record<string, unknown> | null = null;
    await mockApi(page, { habitsToday: habitsWithOneDone });
    await page.route('**/habits/1/completions', (route) => {
      body = JSON.parse(route.request().postData() ?? '{}');
      route.fulfill({ status: 201, json: { id: 1 } });
    });
    await page.goto('/');
    await page.getByRole('button', { name: /^Mark "Bath" done$/ }).click();
    await expect.poll(() => body).not.toBeNull();
    expect(Object.keys(body ?? {})).toContain('occurred_on');
  });

  test('un-ticking DELETEs that day rather than posting again', async ({ page }) => {
    // ⚠️ The whole "or unmark if pressed by mistake" half of the request.
    let method: string | null = null;
    await mockApi(page, { habitsToday: habitsWithOneDone });
    await page.route('**/habits/2/completions/**', (route) => {
      method = route.request().method();
      route.fulfill({ status: 204, body: '' });
    });
    await page.goto('/');
    await page.getByRole('button', { name: /^Un-mark "Read" done$/ }).click();
    await expect.poll(() => method).toBe('DELETE');
  });

  test('a paused Habit KEEPS its control', async ({ page }) => {
    // ⚠️ Reversed by ticket 115, deliberately. This asserted
    // `toHaveCount(0)` — written when "paused" and "not scheduled" were
    // treated as one thing. They are not (LVTM-0022), and LVTM-0024's
    // "met wins over paused" means a paused period logged anyway still
    // closes MET and still earns.
    //
    // Folding them together blanked the tick on every rest day, so the
    // one thing a rest day promises — "I still want to do some of these
    // and earn from it" — was the one thing it prevented. The blank slot
    // belongs to `period_required === 0` alone, which the sibling test
    // in `mobile`/`today` now pins separately.
    await mockApi(page, {
      habitsToday: {
        items: [{ ...habitsWithOneDone.items[0], paused: true }],
        empty: null,
      },
    });
    await page.goto('/');
    await expect(page.getByRole('button', { name: /^(Mark|Un-mark) "Bath" done$/ })).toHaveCount(1);
  });

  test('a gauge row can show what was logged, and remove one', async ({ page }) => {
    let voided: string | null = null;
    await mockApi(page, {
      gauges: {
        items: [
          { allowance_id: 12, name: 'Caffeine', area_id: 1, direction: 'cap', period: 'day',
            unit: 'COUNT', remaining: 1, bound: 2, pace: null, breached: false, paused: false,
            pinned: false },
        ],
        empty: null,
      },
      dayEntries: [
        { id: 501, amount: 1, unit: 'COUNT', note: 'morning', created_at: '2026-09-19T08:00:00Z',
          allowance_id: 12, allowance_name: 'Caffeine' },
      ],
    });
    await page.route('**/entries/501', (route) => {
      voided = route.request().method();
      route.fulfill({ status: 204, body: '' });
    });
    await page.goto('/');

    // ⚠️ Closed by default — a drawer open on every row would cost a
    // request per gauge and bury the page.
    await expect(page.locator('.entries-list')).toHaveCount(0);

    await page.getByRole('button', { name: /Show what was logged against Caffeine/ }).click();
    await expect(page.locator('.entries-list')).toBeVisible();
    await expect(page.locator('.entries-list')).toContainText('morning');

    await page.getByRole('button', { name: /Remove this .* entry/ }).click();
    await expect.poll(() => voided).toBe('DELETE');
  });

  test('the remove control is separate from the + control', async ({ page }) => {
    // ⚠️ Adding and removing are opposite acts and must not share one
    // gesture — and a hidden long-press would be undiscoverable, which is
    // how the row came to look add-only in the first place.
    //
    // ⚠️ `DAY_USD_GAUGE`, not the default: `DEFAULT_GAUGE_ITEM` is
    // `period: 'week'` and sits inside the collapsed group, so `.gauge-row`
    // matches nothing at all (the trap ticket 73 documented).
    await mockApi(page, { gauges: DAY_USD_GAUGE });
    await page.goto('/');
    const row = page.locator('.gauge-row').first();
    await expect(row.locator('.gauge-row__add')).toHaveCount(1);
    await expect(row.locator('.gauge-row__entries')).toHaveCount(1);
  });
});


test('a paused habit keeps its tick — a rest day is not an unscheduled day', async ({ page }) => {
  // ⚠️ Ticket 115. `notDue={notDue || h.paused}` blanked the control on
  // every rest day, so the one thing a rest day promises — "I still want
  // to do some of these and earn from it" (LVTM-0024, met wins over
  // paused) — was the one thing it prevented. `required: 0` still gets
  // the blank slot, because then there is no period to log against at
  // all; the two must not collapse into one (LVTM-0022).
  await mockApi(page, {
    habitsToday: {
      items: [
        { entity_kind: 'habit', entity_id: 1, name: 'Rest day habit', area_id: 1, pinned: false,
          breached: false, paused: true, current_streak: 4, shields_held: 0,
          cadence: 'day', period_done: 0, period_required: 1, done_today: false },
        { entity_kind: 'habit', entity_id: 2, name: 'Unscheduled habit', area_id: 1, pinned: false,
          breached: false, paused: false, current_streak: 0, shields_held: 0,
          cadence: 'day', period_done: 0, period_required: 0, done_today: false },
      ],
      empty: null,
    },
  });
  await page.goto('/');

  const paused = page.locator('.rows > li', { hasText: 'Rest day habit' });
  await expect(paused.locator('button.task-check')).toHaveCount(1);
  await expect(paused.locator('.row-paused')).toHaveCount(1);

  const unscheduled = page.locator('.rows > li', { hasText: 'Unscheduled habit' });
  await expect(unscheduled.locator('button.task-check')).toHaveCount(0);
  await expect(unscheduled.locator('.task-check--none')).toHaveCount(1);
});

test('a frozen habit offers a way out, and only when this row can take it', async ({ page }) => {
  // ⚠️ Ticket 119. `FreezeButton` rendered a static `<span>frozen</span>`
  // — a state with no way out. That is the one-way affordance ticket 90
  // removed from the gauge row, reintroduced by 98 one component over.
  //
  // ⚠️ The control appears only when this row's OWN pause is the sole
  // cause. Frozen by the standing rest-day rule, voiding it would change
  // nothing visible, so the row says which it is instead of offering a
  // button that lies.
  let deleted: string | null = null;
  await page.route('**/habits/*/pause/*', (route) => {
    deleted = route.request().url();
    return route.fulfill({ status: 204, body: '' });
  });
  await mockApi(page, {
    habitsToday: {
      items: [
        { entity_kind: 'habit', entity_id: 7, name: 'Own pause', area_id: 1, pinned: false,
          breached: false, paused: true, current_streak: 4, shields_held: 0, cadence: 'day',
          period_done: 0, period_required: 1, done_today: false,
          pause_id: 16, pause_undoable_here: true, pause_day_frozen: false, pause_rest_day: false },
        { entity_kind: 'habit', entity_id: 8, name: 'Rest day one', area_id: 1, pinned: false,
          breached: false, paused: true, current_streak: 4, shields_held: 0, cadence: 'day',
          period_done: 0, period_required: 1, done_today: false,
          pause_id: null, pause_undoable_here: false, pause_day_frozen: false, pause_rest_day: true },
      ],
      empty: null,
    },
  });
  await page.goto('/');

  // Freeze now lives behind the row's `⋯` menu (streak redesign): the
  // accessible names `Freeze "x" for <day>` / `Un-freeze "x" for <day>` are
  // unchanged, they are just inside the sheet.
  const own = page.locator('.rows > li', { hasText: 'Own pause' });
  await own.getByRole('button', { name: 'More for Own pause' }).click();
  const undo = page.getByRole('button', { name: /Un-freeze "Own pause"/ });
  await expect(undo).toHaveCount(1);

  // ⚠️ The rest-day row gets NO button — asserting only that the first
  // row has one would pass for a control rendered on both.
  await undo.click();
  await expect.poll(() => deleted).toContain('/habits/7/pause/16');

  const rest = page.locator('.rows > li', { hasText: 'Rest day one' });
  await expect(rest).toContainText('Resting today');
  await rest.getByRole('button', { name: 'More for Rest day one' }).click();
  await expect(page.getByRole('button', { name: /Un-freeze/ })).toHaveCount(0);
  await expect(page.getByRole('dialog')).toContainText('rest day');
});
