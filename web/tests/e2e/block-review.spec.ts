import { test, expect } from '@playwright/test';
import { mockBlockReview } from './blockReviewFixtures';

/**
 * `/block-review` (ticket 113) -- the data-gate refusal (the state this
 * page shows for weeks against the real database), the due-and-ready
 * state, generating a note with its proposed diff, and applying a
 * confirmed, per-Slot-selected subset of it.
 */

test('the data-gate refusal names every short series and offers no action', async ({ page }) => {
  await mockBlockReview(page, { due: false, gateOk: false });
  await page.goto('/block-review?program_id=1');

  await expect(page.getByText('Not enough data yet')).toBeVisible();
  await expect(page.getByText('22 of 28 days of weigh-ins')).toBeVisible();
  await expect(page.getByText('0 of 21 days with calories logged')).toBeVisible();
  await expect(page.getByText('0 of 8 sessions')).toBeVisible();
  // No "Generate review" affordance while the gate is unmet.
  await expect(page.getByRole('button', { name: 'Generate review' })).toHaveCount(0);
});

test('gate cleared but not due shows a plain waiting message, no button', async ({ page }) => {
  await mockBlockReview(page, { due: false, gateOk: true });
  await page.goto('/block-review?program_id=1');

  await expect(page.getByTestId('block-review-not-due')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Generate review' })).toHaveCount(0);
});

test('due and gate-cleared: generating shows the note and the proposed diff', async ({ page }) => {
  await mockBlockReview(page, { due: true, gateOk: true });
  await page.goto('/block-review?program_id=1');

  await page.getByRole('button', { name: 'Generate review' }).click();

  await expect(page.getByTestId('block-review-note')).toContainText('Solid block overall');
  await expect(page.getByText('Bench Press')).toBeVisible();
  await expect(page.getByText('135.0 lb → 145.0 lb')).toBeVisible();
});

test('apply requires a selection and writes only what was ticked', async ({ page }) => {
  let applyBody: { confirmed: boolean; selected_slot_ids: number[] } | null = null;
  await mockBlockReview(page, { due: true, gateOk: true, applyWritten: 1 });
  await page.route('**/block-review/apply', async (route) => {
    applyBody = route.request().postDataJSON();
    return route.fulfill({ json: { ok: true, written: 1 } });
  });
  await page.goto('/block-review?program_id=1');

  await page.getByRole('button', { name: 'Generate review' }).click();
  await expect(page.getByText('Bench Press')).toBeVisible();

  const applyButton = page.getByRole('button', { name: /Apply \(0 selected\)/ });
  await expect(applyButton).toBeVisible();

  await page.getByRole('checkbox', { name: /Bench Press/ }).check();
  await page.getByRole('button', { name: /Apply \(1 selected\)/ }).click();

  await expect(page.getByTestId('block-review-applied')).toContainText('Applied 1 change');
  expect(applyBody).not.toBeNull();
  expect(applyBody?.confirmed).toBe(true);
  expect(applyBody?.selected_slot_ids).toEqual([11]);
});
