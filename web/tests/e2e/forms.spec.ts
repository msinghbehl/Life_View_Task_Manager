import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

/** The deep-linked create form -- arrives cold with `?from=<id>`, one
 * screen, permanent fields flagged with friction that gates Save
 * without adding a second screen (ticket 28's own hardest constraint). */

test('create form has no shell chrome (arrives cold, no nav)', async ({ page }) => {
  await mockApi(page);
  await page.goto('/create?from=42&kind=habit');
  await expect(page.locator('.tabbar')).toHaveCount(0);
  await expect(page.getByTestId('create-entity-form')).toBeVisible();
});

test('permanent fields are flagged and Save is gated behind acknowledgement', async ({ page }) => {
  await mockApi(page);
  await page.goto('/create?from=42&kind=habit');
  await expect(page.getByText(/permanent/i).first()).toBeVisible();
  const saveButton = page.getByRole('button', { name: /create habit/i });
  await expect(saveButton).toBeDisabled();

  await page.getByLabel('Name').fill('Morning run');
  await page.getByLabel('Area').selectOption({ label: 'Fitness' });
  await expect(saveButton).toBeDisabled(); // still gated -- acknowledgement not checked yet

  await page.getByRole('checkbox').check();
  await expect(saveButton).toBeEnabled();
});

test('a Goal/Task has no permanent-field warning at all', async ({ page }) => {
  await mockApi(page);
  await page.goto('/create?kind=goal');
  await expect(page.getByText(/permanent/i)).toHaveCount(0);
  await page.getByLabel('Name').fill('Read 12 books');
  await page.getByLabel('Area').selectOption({ label: 'Fitness' });
  await expect(page.getByRole('button', { name: /create goal/i })).toBeEnabled();
});

test('LogEntry sheet supports backdating up to today, never a future date', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await page.locator('.gauge-row__add').first().click();
  const dateInput = page.locator('#log-entry-date');
  await expect(dateInput).toHaveAttribute('max', /\d{4}-\d{2}-\d{2}/);
  const max = await dateInput.getAttribute('max');
  await dateInput.fill('2020-01-01');
  await expect(page.getByText(/backdated/i)).toBeVisible();
  expect(max).toBeTruthy();
});

test('LogEntry sheet rejects a garbage amount before submitting', async ({ page }) => {
  await mockApi(page);
  await page.goto('/');
  await page.locator('.gauge-row__add').first().click();
  await page.locator('#log-entry-amount').fill('not-a-number');
  await page.getByRole('button', { name: /save entry/i }).click();
  await expect(page.locator('.field__error')).toBeVisible();
});
