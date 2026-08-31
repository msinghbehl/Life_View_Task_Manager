import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

/**
 * Today's invariants (ticket 28's own testing decisions): fixed section
 * order that never reorders, no range control anywhere, nothing
 * truncates however long a list runs, and the alert zone is truly
 * absent -- not rendered empty -- on a good day.
 */

const SECTION_ORDER = ['What\'s left', 'Habits', 'Due today', 'Open loops'];

test('section order is fixed regardless of data state', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  const headings = await page.locator('h2.eyebrow span').first().allTextContents();
  // Re-query the full ordered list of first-span text per heading.
  const allHeadingFirstSpans = await page.$$eval('h2.eyebrow', (nodes) =>
    nodes.map((n) => n.querySelector('span')?.textContent?.trim()),
  );
  expect(allHeadingFirstSpans.filter(Boolean)).toEqual(SECTION_ORDER);
  expect(headings.length).toBeGreaterThan(0);
});

test('order is unchanged on an alert-zone day', async ({ page }) => {
  await mockApi(page, {
    unclassified: [{ id: 1, raw_text: 'held text', captured_at: '2026-08-30' }],
    overdueGoals: [{ goal_id: 1, name: 'Overdue goal', area_id: 1, days_overdue: 5, slips_exhausted: false }],
  });
  await page.goto('/');
  const allHeadingFirstSpans = await page.$$eval('h2.eyebrow', (nodes) =>
    nodes.map((n) => n.querySelector('span')?.textContent?.trim()),
  );
  expect(allHeadingFirstSpans.filter(Boolean)).toEqual(SECTION_ORDER);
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
  const manyTasks = {
    items: Array.from({ length: 40 }, (_, i) => ({
      id: i + 1,
      kind: 'task',
      body: `Task number ${i + 1}`,
      area_id: 1,
      status: 'open',
      due_date: '2026-08-31',
      created_at: '2026-08-01',
    })),
    empty: null,
  };
  await mockApi(page, { dueToday: manyTasks });
  await page.goto('/');
  await expect(page.getByText(/\+\d+ more/i)).toHaveCount(0);
  const dueSection = page.locator('section', { has: page.locator('#due-today-heading') });
  await expect(dueSection.locator('.rows > li')).toHaveCount(40);
});

test('inbox row reads as a drained-queue win when clear', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await expect(page.locator('.inbox-row--clear')).toBeVisible();
  await expect(page.locator('.inbox-row--clear')).toContainText('Inbox clear');
});
