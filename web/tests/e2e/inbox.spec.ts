import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

test('Unclassified renders above Unsorted', async ({ page }) => {
  await mockApi(page, {
    unclassified: [{ id: 1, raw_text: 'held text', captured_at: '2026-08-30' }],
    unsorted: { items: [{ id: 2, kind: 'item', body: 'Unsorted item', area_id: null, status: 'unsorted', due_date: null, created_at: '2026-08-29' }], empty: null },
  });
  await page.goto('/inbox');
  // Auto-retrying: a one-shot `$$eval` read the headings before the data
  // arrived and saw none whenever the dev server was cold.
  await expect(page.locator('h2.eyebrow > span:first-child')).toHaveText(['Unclassified', 'Unsorted']);
});

test('a drained inbox reads as a win, not a broken page', async ({ page }) => {
  await mockApi(page);
  await page.goto('/inbox');
  const win = page.locator('[data-empty-kind="empty-and-complete"]');
  await expect(win).toBeVisible();
  await expect(win).toContainText('Inbox drained');
});

test('/inbox has no bottom-nav slot', async ({ page }) => {
  await mockApi(page);
  await page.goto('/inbox');
  await expect(page.locator('.tabbar')).toHaveCount(0);
});
