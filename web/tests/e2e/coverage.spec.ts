import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';
import { mockCoverage } from './coverageFixtures';

/**
 * Ticket 110's Coverage panel on the Fitness Area page -- LVTM-0017 (one
 * generic Area layout; the panel renders iff the Area has an active
 * training Program) and LVTM-0018 (one panel, `7d`/`30d` as a mode
 * switch, never a second widget).
 */

test('renders every muscle with its band status and the secondary-weight disclosure', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await page.goto('/areas/1');

  const panel = page.locator('.coverage-panel');
  await expect(panel).toBeVisible();
  await expect(panel.getByText('Coverage')).toBeVisible();

  // One of each status this phase defines, per `coverageFixtures.ts`.
  await expect(panel.getByText('BELOW MV').first()).toBeVisible();
  await expect(panel.getByText('MAINTAINING').first()).toBeVisible();
  await expect(panel.getByText('IN BAND').first()).toBeVisible();
  await expect(panel.getByText('ABOVE MAV').first()).toBeVisible();
  await expect(panel.getByText('SUPPORT').first()).toBeVisible();

  // ADR 0035's one hard requirement: the 0.5-for-a-secondary convention
  // must be stated on screen, not just known server-side.
  await expect(panel.getByText(/declared convention/i)).toBeVisible();
});

test('a support muscle never shows the BELOW MV badge, however small its own figure', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await page.goto('/areas/1');

  const forearmsRow = page.locator('.coverage-panel__rows > li', { hasText: 'forearms' });
  await expect(forearmsRow.getByText('SUPPORT')).toBeVisible();
  await expect(forearmsRow.getByText('BELOW MV')).toHaveCount(0);
});

test('switching the window refetches and the figures change (LVTM-0018: one panel, two windows)', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await page.goto('/areas/1');

  const chestRow = page.locator('.coverage-panel__rows > li', { hasText: 'chest' });
  await expect(chestRow.locator('.coverage-panel__sets')).toHaveText('14.0');

  await page.getByRole('radio', { name: '30d' }).click();
  await expect(chestRow.locator('.coverage-panel__sets')).toHaveText('56.0');

  // Still exactly one Coverage panel -- a second widget was never
  // mounted for the other window.
  await expect(page.locator('.coverage-panel')).toHaveCount(1);
});

test('the swap offer appears only on a BELOW MV row and is fetched lazily on expand', async ({ page }) => {
  await mockApi(page);
  const coverage = await mockCoverage(page);
  await page.goto('/areas/1');

  const calvesRow = page.locator('.coverage-panel__rows > li', { hasText: 'calves' });
  const chestRow = page.locator('.coverage-panel__rows > li', { hasText: 'chest' });

  await expect(calvesRow.getByRole('button', { name: 'swap?' })).toBeVisible();
  await expect(chestRow.getByRole('button', { name: 'swap?' })).toHaveCount(0);

  expect(coverage.swapCallCount()).toBe(0);
  await calvesRow.getByRole('button', { name: 'swap?' }).click();
  await expect(calvesRow.getByText('Standing Calf Raise')).toBeVisible();
  expect(coverage.swapCallCount()).toBe(1);
});

test('the swap offer never writes -- it is plain text, never a link or an apply control', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await page.goto('/areas/1');

  const calvesRow = page.locator('.coverage-panel__rows > li', { hasText: 'calves' });
  await calvesRow.getByRole('button', { name: 'swap?' }).click();
  const offer = calvesRow.locator('.coverage-panel__swap');
  await expect(offer).toBeVisible();
  // No link and no button other than the toggle itself inside the
  // expanded offer -- ADR 0035: an offer, never an apply control.
  await expect(offer.locator('a')).toHaveCount(0);
  await expect(offer.locator('button')).toHaveCount(0);
});

test('renders nothing when the Area has no active training Program', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page, { programs: null });
  await page.goto('/areas/1');
  await expect(page.getByTestId('area-page')).toBeVisible();
  await expect(page.locator('.coverage-panel')).toHaveCount(0);
});

test('each muscle shows days since it was last trained: today, Nd ago, never (158 D2)', async ({ page }) => {
  await mockApi(page);
  await mockCoverage(page);
  await page.goto('/areas/1');

  const ago = (muscle: string) =>
    page.locator('.coverage-panel__rows > li', { hasText: muscle }).locator('.coverage-panel__ago');
  await expect(ago('chest')).toHaveText('today');
  await expect(ago('biceps')).toHaveText('3d ago');
  await expect(ago('hamstrings')).toHaveText('45d ago');
  await expect(ago('calves')).toHaveText('never');

  // Not windowed: the same figure under 30d.
  await page.getByRole('radio', { name: '30d' }).click();
  await expect(ago('hamstrings')).toHaveText('45d ago');
});
