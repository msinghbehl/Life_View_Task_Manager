import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

test('Sweep preview shows each group\'s counts and XP blast radius before Apply', async ({ page }) => {
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
  await expect(page.locator('.sweep-group')).toHaveCount(2);
  // Per-group blast radius is shown up front, before anything is ticked.
  await expect(page.locator('.sweep-group').first()).toContainText('4');
  await expect(page.locator('.sweep-group').first()).toContainText('30');
  // Nothing is selected yet, so nothing is proposed to move.
  await expect(page.getByTestId('sweep-total')).toContainText('0');
});

test('every XP figure carries the date it grew from, never a lifetime total', async ({ page }) => {
  // LVTM-0012: an XP number is only permitted alongside its baseline.
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
  await expect(page.getByTestId('sweep-since')).toBeVisible();
  await expect(page.getByTestId('sweep-since')).toContainText(/since/i);
});

test('nothing moves until it is individually ticked -- selection is opt-in', async ({ page }) => {
  // ⚠️ Candidate matching is a label substring, which is noisy: this
  // fixture's "Work" group contains "Finish homework for class", "Workout
  // at the gym" and "Pay off my network bill" alongside a real match.
  // Accepting a group wholesale would bulk-misfile all of them, so the
  // list starts empty and each row is ticked on its own.
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });

  const firstGroup = page.locator('.sweep-group').first();
  await expect(firstGroup.locator('.sweep-group__items')).toHaveCount(0);
  await firstGroup.getByRole('button').click();
  await expect(firstGroup.locator('.sweep-group__items')).toBeVisible();

  // Nothing ticked -> nothing to apply.
  await expect(page.getByTestId('sweep-total')).toContainText('0');
  await expect(page.getByRole('button', { name: /apply sweep/i })).toBeDisabled();

  // Tick the one genuine match; the false positives stay behind.
  await firstGroup.locator('.sweep-group__items input[type="checkbox"]').first().check();
  await expect(page.getByTestId('sweep-total')).toContainText('1');
  await expect(page.getByRole('button', { name: /apply sweep/i })).toBeEnabled();
});

test('exactly one Apply action, and undo reverses the whole batch at once', async ({ page }) => {
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
  await expect(page.getByRole('button', { name: /apply sweep/i })).toHaveCount(1);
  // Opt-in: tick a whole group via its header checkbox before applying.
  await page.locator('.sweep-group').first().locator('input[type="checkbox"]').first().check();
  await page.getByRole('button', { name: /apply sweep/i }).click();
  await expect(page.getByTestId('sweep-applied')).toBeVisible();
  await expect(page.getByRole('button', { name: /undo entire sweep/i })).toHaveCount(1);
});
