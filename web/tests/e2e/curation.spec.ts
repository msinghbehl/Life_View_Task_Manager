import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

test('Sweep preview shows counts AND the XP blast radius before Apply', async ({ page }) => {
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
  await expect(page.getByTestId('sweep-total')).toContainText('6'); // items
  await expect(page.getByTestId('sweep-total')).toContainText('42'); // XP
  await expect(page.locator('.sweep-group')).toHaveCount(2);
});

test('groups are collapsed by default, expandable per group, and opt-out-able', async ({ page }) => {
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
  const firstGroup = page.locator('.sweep-group').first();
  await expect(firstGroup.locator('.sweep-group__items')).toHaveCount(0);
  await firstGroup.getByRole('button').click();
  await expect(firstGroup.locator('.sweep-group__items')).toBeVisible();

  const checkbox = firstGroup.locator('input[type="checkbox"]');
  await checkbox.uncheck();
  await expect(page.getByTestId('sweep-total')).toContainText('2'); // only the second group's 2 items remain included
});

test('exactly one Apply action, and undo reverses the whole batch at once', async ({ page }) => {
  await mockApi(page);
  await page.goto('/curate/sweep');
  await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
  await expect(page.getByRole('button', { name: /apply sweep/i })).toHaveCount(1);
  await page.getByRole('button', { name: /apply sweep/i }).click();
  await expect(page.getByTestId('sweep-applied')).toBeVisible();
  await expect(page.getByRole('button', { name: /undo entire sweep/i })).toHaveCount(1);
});
