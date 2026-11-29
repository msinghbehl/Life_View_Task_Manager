import { expect, test, type Page } from '@playwright/test';
import { mockApi } from './fixtures';
import { GOALS, mockFitness } from './areaFixtures';

/** Streak ring, chip, detail sheet, `⋯` menu, Shield toast and the loud
 * freeze count (the streaks/shields/freeze redesign). */

const habit = (entity_id: number, name: string, extra: object = {}) => ({
  entity_kind: 'habit', entity_id, name, area_id: 1, pinned: false, breached: false, paused: false,
  cadence: 'day', period_done: 0, period_required: 1, done_today: false,
  current_streak: 9, best_streak: 31, shields_held: 1, next_shield_at: 10, prev_shield_at: 0, shield_cap: 2,
  frozen_days_this_month: 0, ...extra,
});
const env = (items: unknown[]) => ({ items, empty: null });
const row = (page: Page, name: string) => page.locator('.rows > li', { hasText: name });

test.describe('streak ring on Today', () => {
  test('shows the count, held Shields as badges, and no emoji or "1d" text', async ({ page }) => {
    await mockApi(page, { habitsToday: env([habit(1, 'Read', { done_today: true, period_done: 1 })]) });
    await page.goto('/');
    const ring = row(page, 'Read').getByRole('button', { name: /streak, 1 Shields held/ });
    await expect(ring).toHaveText('9');
    await expect(ring).toHaveAttribute('data-active', 'yes');
    await expect(ring.getByTestId('shield-badges').locator('svg')).toHaveCount(1);
    const text = await page.locator('main').innerText();
    expect(text).not.toContain('🛡');
    expect(text).not.toMatch(/\b\d+d\b/);
    expect(text).not.toContain('✓ 9');
  });

  test('is muted when the Habit is not kept today', async ({ page }) => {
    await mockApi(page, { habitsToday: env([habit(1, 'Read')]) });
    await page.goto('/');
    await expect(row(page, 'Read').locator('.streak-ring')).not.toHaveAttribute('data-active', 'yes');
  });

  test('a weekly Habit shows its week inside the ring, not a misleading 0', async ({ page }) => {
    await mockApi(page, {
      habitsToday: env([habit(2, 'Gym', { cadence: 'week', period_done: 2, period_required: 3, current_streak: 0, next_shield_at: 10 })]),
    });
    await page.goto('/');
    await page.getByRole('button', { name: /This week/ }).click();
    await expect(row(page, 'Gym').locator('.streak-ring')).toContainText('2/3');
  });

  test('opens the detail sheet: Streak, Best, Shields x/2 and the next Shield', async ({ page }) => {
    await mockApi(page, { habitsToday: env([habit(1, 'Read')]) });
    await page.goto('/');
    await row(page, 'Read').locator('.streak-ring').click();
    const sheet = page.getByRole('dialog');
    await expect(sheet).toContainText('Streak');
    await expect(sheet.locator('dd').nth(0)).toHaveText('9');
    await expect(sheet.locator('dd').nth(1)).toHaveText('31');
    await expect(sheet.locator('dd').nth(2)).toHaveText('1/2');
    await expect(sheet).toContainText('1 more days earns a Shield at 10');
  });

  test('holding the maximum says another Shield will not be added', async ({ page }) => {
    await mockApi(page, {
      habitsToday: env([habit(1, 'Read', { current_streak: 23, shields_held: 2, next_shield_at: 25, prev_shield_at: 10 })]),
    });
    await page.goto('/');
    await row(page, 'Read').locator('.streak-ring').click();
    await expect(page.getByRole('dialog')).toContainText('You hold the maximum 2 Shields. Reaching 25 will not add another');
  });
});

test.describe('Freeze lives behind the row menu', () => {
  test('a row has a 34px "More for" button and no inline freeze word', async ({ page }) => {
    await mockApi(page, { habitsToday: env([habit(1, 'Read')]) });
    await page.goto('/');
    const more = row(page, 'Read').getByRole('button', { name: 'More for Read' });
    const box = await more.boundingBox();
    expect(box?.width).toBeGreaterThanOrEqual(34);
    expect(box?.height).toBeGreaterThanOrEqual(34);
    await expect(row(page, 'Read')).not.toContainText(/freeze/i);
  });

  test('Freeze today shows the monthly count and posts the freeze', async ({ page }) => {
    let body: unknown = null;
    await page.route('**/habits/1/pause', (route) => {
      body = route.request().postDataJSON();
      return route.fulfill({ status: 201, json: { id: 5, frozen: true } });
    });
    await mockApi(page, { habitsToday: env([habit(1, 'Read', { frozen_days_this_month: 1 })]) });
    await page.goto('/');
    await row(page, 'Read').getByRole('button', { name: 'More for Read' }).click();
    const freeze = page.getByRole('button', { name: /^Freeze "Read" for / });
    await expect(freeze).toContainText('1 this month');
    await freeze.click();
    await page.getByPlaceholder('why? (optional)').fill('flying');
    await page.getByRole('button', { name: 'confirm' }).click();
    await expect.poll(() => body).toMatchObject({ reason: 'flying' });
  });

  test('a weekly Habit offers "Freeze this week", because a pause lets its whole week off (ticket 127)', async ({ page }) => {
    await mockApi(page, {
      habitsToday: env([habit(2, 'Gym', { cadence: 'week', period_done: 1, period_required: 3 })]),
    });
    await page.goto('/');
    await page.getByRole('button', { name: /This week/ }).click();
    await row(page, 'Gym').getByRole('button', { name: 'More for Gym' }).click();
    const freeze = page.getByRole('button', { name: 'Freeze "Gym" for this week' });
    await expect(freeze).toContainText('Freeze this week');
    await expect(freeze).toContainText('This week is not owed');
    await expect(freeze).not.toContainText('today');
  });

  test('the count rides the row only from the loud threshold (3 this month)', async ({ page }) => {
    await mockApi(page, {
      habitsToday: env([
        habit(1, 'Two', { frozen_days_this_month: 2 }),
        habit(2, 'Three', { frozen_days_this_month: 3 }),
      ]),
    });
    await page.goto('/');
    await expect(row(page, 'Two').locator('.row-frozen-count')).toHaveCount(0);
    await expect(row(page, 'Three').locator('.row-frozen-count')).toHaveText('❄3');
  });

  test('a frozen row rests: chip in place of the streak, dashed tick, undo inside the menu', async ({ page }) => {
    await mockApi(page, {
      habitsToday: env([habit(1, 'Read', { paused: true, pause_id: 9, pause_undoable_here: true, pause_day_frozen: false, pause_rest_day: false })]),
    });
    await page.goto('/');
    const r = row(page, 'Read');
    await expect(r).toContainText('Resting today');
    await expect(r.locator('.streak-ring')).toHaveCount(0);
    await expect(r.locator('.task-check')).toHaveCSS('border-top-style', 'dashed');
    await r.getByRole('button', { name: 'More for Read' }).click();
    await expect(page.getByRole('button', { name: /^Un-freeze "Read" for / })).toBeVisible();
  });

  test('"Streak & Shields" in the menu opens the detail sheet', async ({ page }) => {
    await mockApi(page, { habitsToday: env([habit(1, 'Read')]) });
    await page.goto('/');
    await row(page, 'Read').getByRole('button', { name: 'More for Read' }).click();
    await page.getByRole('button', { name: /Streak & Shields/ }).click();
    await expect(page.getByRole('dialog')).toContainText('Best');
  });
});

test.describe('Shield earned', () => {
  // ⚠️ A Shield exists only once its period closes, so it is announced the
  // period AFTER, from the server's `shield_earned_at` -- never on a tick.
  async function arrange(page: Page, earnedAt: number | null) {
    await mockApi(page, {});
    await page.route('**/widgets/streak-panel*entity_kind=habit*window=today*', (route) =>
      route.fulfill({
        json: env([habit(1, 'Read', { shields_held: 1, current_streak: 11, next_shield_at: 25, prev_shield_at: 10, shield_earned_at: earnedAt })]),
      }),
    );
  }

  test('the day after a milestone, the ring announces the new Shield and the sheet says when', async ({ page }) => {
    await arrange(page, 10);
    await page.goto('/');
    const ring = row(page, 'Read').locator('.streak-ring');
    await expect(ring).toHaveAttribute('data-new', 'yes');
    await expect(ring).toHaveAttribute('aria-label', /new Shield earned at 10/);
    await ring.click();
    await expect(page.getByRole('dialog')).toContainText('New Shield, earned at 10 when the last day closed.');
  });

  test('with no Shield earned by the last period, nothing is announced', async ({ page }) => {
    await arrange(page, null);
    await page.goto('/');
    const ring = row(page, 'Read').locator('.streak-ring');
    await expect(ring).toHaveAttribute('aria-label', /1 Shields held\. Details/);
    await expect(ring).not.toHaveAttribute('data-new', 'yes');
    await ring.click();
    await expect(page.getByRole('dialog')).not.toContainText('New Shield');
  });
});

test.describe('Area page links', () => {
  test('the heatmap is scoped to the Area and says so', async ({ page }) => {
    await mockFitness(page);
    const seen: string[] = [];
    await page.route('**/widgets/heatmap*', (route) => {
      seen.push(route.request().url());
      return route.fulfill({ json: env([{ date: '2026-08-01', state: 'all_satisfied' }]) });
    });
    await page.goto('/areas/1');
    await expect(page.getByText('Everything in Fitness')).toBeVisible();
    await expect.poll(() => seen.some((u) => new URL(u).searchParams.getAll('area_id').includes('1'))).toBe(true);
    await expect(page.getByRole('heading', { level: 1, name: 'Fitness' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Back to Areas' })).toBeVisible();
  });

  test('link a Habit from the Goal block, see it inside the Goal and out of the loose list', async ({ page }) => {
    await mockFitness(page);
    const posts: unknown[] = [];
    let linked = false;
    await page.route('**/goals/3/links', (route) => {
      posts.push(route.request().postDataJSON());
      linked = true;
      return route.fulfill({ status: 201, json: { link_id: 1 } });
    });
    await page.route('**/widgets/goal-progress*', async (route) => {
      const items = GOALS.items.map((g) =>
        g.goal_id === 3 && linked
          ? { ...g, linked: { ...g.linked, habits: [{ id: 13, name: 'Stretch 10 min', home_area_id: 1, badged_home_area: false }] } }
          : g,
      );
      return route.fulfill({ json: { items, empty: null } });
    });
    await page.route('**/widgets/streak-panel*entity_kind=habit*', async (route) => {
      const u = new URL(route.request().url());
      const now = u.searchParams.get('window') === 'today';
      const all = [11, 12, 13].map((id) => ({
        entity_kind: 'habit', entity_id: id, name: { 11: 'Log weight', 12: 'Gym', 13: 'Stretch 10 min' }[id],
        area_id: 1, pinned: false, breached: false, paused: false,
        ...(now ? { current_streak: 5, cadence: 'day', period_done: 1, period_required: 1 } : { period_outcomes: ['met'] }),
      }));
      const absorbed = new Set([11, 12, ...(linked ? [13] : [])]);
      const everywhere = u.searchParams.get('all_areas') === 'true';
      return route.fulfill({ json: env(everywhere ? all : all.filter((h) => !absorbed.has(h.entity_id))) });
    });
    await page.goto('/areas/1');
    await expect(page.locator('section:not(.goal) [data-row-name]', { hasText: 'Stretch 10 min' })).toHaveCount(1);

    const goal = page.locator('section.goal', { hasText: 'Run 600 minutes' });
    await goal.getByRole('button', { name: '+ Link a habit or allowance' }).click();
    const sheet = page.getByRole('dialog');
    await sheet.getByRole('checkbox', { name: /Stretch 10 min/ }).check();
    await sheet.getByRole('button', { name: 'Save links' }).click();
    await expect.poll(() => posts).toEqual([{ entity_kind: 'habit', entity_id: 13 }]);

    await expect(goal.locator('[data-row-name]', { hasText: 'Stretch 10 min' })).toHaveCount(1);
    await expect(page.locator('section:not(.goal) [data-row-name]', { hasText: 'Stretch 10 min' })).toHaveCount(0);
    await expect(page.locator('[data-row-name]', { hasText: 'Stretch 10 min' })).toHaveCount(1);
    await page.waitForLoadState('networkidle'); // refetches finish while the mocks are registered
  });

  test('link an open Task from the Goal block, see it inside the Goal with its due date', async ({ page }) => {
    await mockFitness(page);
    const posts: unknown[] = [];
    let linked = false;
    await page.route('**/goals/3/links', (route) => {
      posts.push(route.request().postDataJSON());
      linked = true;
      return route.fulfill({ status: 201, json: { link_id: 7 } });
    });
    await page.route('**/widgets/filtered-list*', (route, request) => {
      const u = new URL(request.url());
      if (u.searchParams.get('status') !== 'Open' || u.searchParams.get('window') !== 'all') return route.fallback();
      return route.fulfill({
        json: env([
          { id: 41, kind: 'Task', body: 'Book physio', area_id: 1, status: 'Open', due_date: '2026-09-03', created_at: '2026-08-01' },
          { id: 42, kind: 'Idea', body: 'A marathon someday', area_id: 1, status: 'Open', due_date: null, created_at: '2026-08-01' },
        ]),
      });
    });
    await page.route('**/widgets/goal-progress*', (route) => {
      const items = GOALS.items.map((g) =>
        g.goal_id === 3 && linked
          ? { ...g, linked: { ...g.linked, tasks: [{ id: 41, name: 'Book physio', home_area_id: 1, badged_home_area: false, status: 'Open', due_date: '2026-09-03' }] } }
          : g,
      );
      return route.fulfill({ json: { items, empty: null } });
    });
    await page.goto('/areas/1');
    const goal = page.locator('section.goal', { hasText: 'Run 600 minutes' });
    await goal.getByRole('button', { name: '+ Link a habit or allowance' }).click();
    const sheet = page.getByRole('dialog');
    await expect(sheet.getByRole('checkbox', { name: /marathon/ })).toHaveCount(0);
    await sheet.getByRole('checkbox', { name: /Book physio/ }).check();
    await sheet.getByRole('button', { name: 'Save links' }).click();
    await expect.poll(() => posts).toEqual([{ entity_kind: 'task', entity_id: 41 }]);
    const row = goal.locator('.area-row', { hasText: 'Book physio' });
    await expect(row).toHaveCount(1);
    await expect(row.locator('.num')).toHaveText(/2026-09-03/);
  });

  test('a failed link surfaces the error and keeps the sheet open', async ({ page }) => {
    await mockFitness(page);
    await page.route('**/goals/3/links', (route) =>
      route.fulfill({ status: 409, json: { detail: 'habit id=13 is already linked to goal 3' } }),
    );
    await page.goto('/areas/1');
    await page.locator('section.goal', { hasText: 'Run 600 minutes' }).getByRole('button', { name: '+ Link a habit or allowance' }).click();
    const sheet = page.getByRole('dialog');
    await sheet.getByRole('checkbox', { name: /Stretch 10 min/ }).check();
    await sheet.getByRole('button', { name: 'Save links' }).click();
    await expect(sheet.getByRole('alert')).toContainText('already linked');
    await expect(sheet).toBeVisible();
    await page.waitForLoadState('networkidle'); // refetches finish while the mocks are registered
  });

  test('unticking a linked item unlinks it', async ({ page }) => {
    await mockFitness(page);
    let url = '';
    await page.route('**/goals/2/links/habit/12', (route) => {
      url = route.request().method();
      return route.fulfill({ json: { unlinked: true } });
    });
    await page.goto('/areas/1');
    await page.locator('section.goal', { hasText: 'Bench 225' }).getByRole('button', { name: '+ Link a habit or allowance' }).click();
    const sheet = page.getByRole('dialog');
    const gym = sheet.getByRole('checkbox', { name: /Gym/ });
    await expect(gym).toBeChecked();
    await gym.uncheck();
    await sheet.getByRole('button', { name: 'Save links' }).click();
    await expect.poll(() => url).toBe('DELETE');
    await page.waitForLoadState('networkidle'); // refetches finish while the mocks are registered
  });

  test('"Link to a goal" from a Today row lists Goals with the same save path', async ({ page }) => {
    await mockFitness(page);
    const posts: unknown[] = [];
    await page.route('**/goals/3/links', (route) => {
      posts.push(route.request().postDataJSON());
      return route.fulfill({ status: 201, json: { link_id: 2 } });
    });
    await page.goto('/');
    await page.getByRole('button', { name: 'More for Stretch 10 min' }).click();
    await page.getByRole('button', { name: /Link to a goal/ }).click();
    const sheet = page.getByRole('dialog');
    await sheet.getByRole('checkbox', { name: /Run 600 minutes/ }).check();
    await sheet.getByRole('button', { name: 'Save links' }).click();
    await expect.poll(() => posts).toEqual([{ entity_kind: 'habit', entity_id: 13 }]);
    // A save refetches every screen; let that finish while the mocks are still registered.
    await page.waitForLoadState('networkidle');
  });
});
