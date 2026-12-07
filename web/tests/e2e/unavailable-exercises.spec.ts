import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';
import { mockCoverage } from './coverageFixtures';
import { mockAvailability } from './availabilityFixtures';

/** Ticket 123: the quiet "Not at my gym" list on the Fitness Area page. */
const ROWS = [
  { exercise_id: 11, name: 'Lying Leg Curl', equipment: 'machine', noted_on: '2026-10-12', note: null },
  { exercise_id: 12, name: 'Cable Crossover', equipment: 'cable', noted_on: '2026-10-13', note: null },
];

test('lists each flagged exercise with its equipment and date', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await mockAvailability(page, { rows: ROWS });
  await page.goto('/areas/1');

  const list = page.locator('.unavailable-exercises');
  await expect(list.getByText('Not at my gym')).toBeVisible();
  await expect(list.getByText('Lying Leg Curl')).toBeVisible();
  await expect(list.getByText('machine')).toBeVisible();
  await expect(list.getByText('2026-10-12')).toBeVisible();
  await expect(list.locator('.num').first()).toHaveCSS('font-family', /JetBrains Mono/);
});

test('renders nothing while nothing is flagged', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await mockAvailability(page, { rows: [] });
  await page.goto('/areas/1');
  await expect(page.locator('.coverage-panel')).toBeVisible();
  await expect(page.locator('.unavailable-exercises')).toHaveCount(0);
});

test('"bring back" removes the row and persists', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  const handle = await mockAvailability(page, { rows: ROWS });
  await page.goto('/areas/1');
  await page.getByRole('button', { name: 'Bring Lying Leg Curl back' }).click();
  await expect(page.locator('.unavailable-exercises').getByText('Lying Leg Curl')).toHaveCount(0);
  expect(handle.rows().map((r) => r.exercise_id)).toEqual([12]);
});
