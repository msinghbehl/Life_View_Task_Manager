import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

const EMPTY_ENVELOPE = { items: [], empty: { reason: 'empty-and-correct' as const, message: 'Nothing here yet.' } };

/** LVTM-0017: one Area component for every Area -- a page rendering two
 * of seven sections (day one) must still look designed, never broken. */

test('a fully empty Area still renders every section with a designed empty state, not a blank page', async ({ page }) => {
  await mockApi(page, {
    gauges: EMPTY_ENVELOPE,
    habits30d: EMPTY_ENVELOPE,
    allowances30d: EMPTY_ENVELOPE,
    goalProgress: EMPTY_ENVELOPE,
    measureChart: EMPTY_ENVELOPE,
    heatmap: { items: [], empty: null },
  });
  await page.goto('/areas/1');
  await expect(page.getByTestId('area-page')).toBeVisible();
  // Every section heading still renders (nothing collapses/disappears).
  const headingTexts = await page.$$eval('h2.eyebrow', (nodes) =>
    nodes.map((n) => n.querySelector('span')?.textContent?.trim()),
  );
  expect(headingTexts).toEqual(['Allowances', 'Habits', 'Discipline', 'Goals', 'Measured', 'Last 30 days']);
  // At least the populated widget's empty-state component rendered
  // (not an unhandled blank div).
  await expect(page.locator('[data-empty-kind]').first()).toBeVisible();
});

test('the same component renders two different Areas (LVTM-0017: no bespoke pages)', async ({ page }) => {
  await mockApi(page);
  await page.goto('/areas/1');
  const areaOneMarkup = await page.getByTestId('area-page').innerHTML();
  await page.goto('/areas/2');
  const areaTwoMarkup = await page.getByTestId('area-page').innerHTML();
  // Same section heading structure regardless of which Area id.
  const headingsFor = (html: string) => [...html.matchAll(/<h2 class="eyebrow"[^>]*>.*?<span[^>]*>([^<]+)</gs)].map((m) => m[1]);
  expect(headingsFor(areaOneMarkup)).toEqual(headingsFor(areaTwoMarkup));
});
