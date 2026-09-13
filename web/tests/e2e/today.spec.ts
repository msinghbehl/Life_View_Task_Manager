import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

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
