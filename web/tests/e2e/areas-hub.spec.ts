import { expect, test } from '@playwright/test';
import { mockApi } from './fixtures';

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto('/areas');
});

const row = (page: import('@playwright/test').Page, name: string) =>
  page.locator('.area-item', { hasText: name });

test('each Area row summarises its goals, highlights and best streak', async ({ page }) => {
  const fit = row(page, 'Fitness');
  await expect(fit.locator('.area-item__sub')).toHaveText('3 goals · Body weight 53% · Calories 1,650 cal left today');
  await expect(fit.locator('.area-item__quiet')).toHaveText('5-day streak');
  await expect(row(page, 'Financial').locator('.area-item__sub')).toHaveText('Discretionary $85.80 left this week');
});

test('every figure on a hub row is in the figure face', async ({ page }) => {
  const fit = row(page, 'Fitness');
  const figures = await fit.locator('.area-item__sub .num').allTextContents();
  expect(figures).toEqual(['3', '53%', '1,650 cal']);
  const family = await fit.locator('.area-item__sub .num').first().evaluate((n) => getComputedStyle(n).fontFamily);
  expect(family).toMatch(/mono/i);
});

test('an empty Area says so instead of showing zeros', async ({ page }) => {
  await expect(row(page, 'Work').locator('.area-item__sub')).toHaveText('Nothing tracked yet');
});

test('the week is seven dots told apart by shape, and Unsorted has no row', async ({ page }) => {
  const dots = row(page, 'Fitness').locator('.area-week i');
  await expect(dots).toHaveCount(7);
  const shapes = await dots.evaluateAll((ns) => ns.map((n) => (n as HTMLElement).dataset.s));
  expect(shapes).toEqual(['met', 'met', 'miss', 'met', 'part', 'none', 'met']);
  await expect(page.locator('.area-item', { hasText: /unsorted/i })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Sweep preview' })).toBeVisible();
});

test('a row still opens its Area and can still be pinned', async ({ page }) => {
  await expect(page.getByRole('button', { name: 'Unpin Fitness' })).toBeVisible();
  await page.getByRole('link', { name: 'Financial Area' }).click();
  await expect(page).toHaveURL(/\/areas\/2$/);
});
