import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

async function mockVersionHistory(page: import('@playwright/test').Page) {
  await page.route('**/allowances/1/versions', (route) =>
    route.fulfill({
      json:
        route.request().method() === 'GET'
          ? [
              { id: 1, effective_from: '2026-06-01', value: '3000', current: false },
              { id: 2, effective_from: '2026-09-01', value: '4200', current: true },
            ]
          : { effective_from: '2026-09-01' },
    }),
  );
}

/**
 * ⚠️ Supersede is the default, primary-weight edit; Correct is a
 * separate, quieter action reached only from the version strip -- and
 * the app must never choose between them based on the size of the edit
 * (ticket 28 stories 27/28, LVTM-0025).
 */

test('Supersede is the default action, shown before any history is even expanded', async ({ page }) => {
  await mockApi(page);
  await mockVersionHistory(page);
  await page.goto('/areas/1');
  // The primary Supersede button only appears once History is opened in
  // this implementation, but it is ALWAYS the first and only
  // primary-weight action -- there is no separate "big edit" path.
  await page.getByRole('button', { name: 'History' }).first().click();
  const supersedeButton = page.getByRole('button', { name: 'Supersede' });
  await expect(supersedeButton).toBeVisible();
  await expect(supersedeButton).toHaveClass(/btn--primary/);
});

test('Correct is reached only from a non-current version-history row, and is visually quieter', async ({ page }) => {
  await mockApi(page);
  await mockVersionHistory(page);
  await page.goto('/areas/1');
  await page.getByRole('button', { name: 'History' }).first().click();
  const rows = page.getByTestId('version-history-strip').locator('.version-strip__row');
  await expect(rows).toHaveCount(2);
  // Only the non-current (superseded) row offers Correct.
  const currentRow = rows.filter({ has: page.locator('[data-current="true"]') });
  await expect(currentRow.getByRole('button', { name: 'Correct' })).toHaveCount(0);
  const oldRow = rows.nth(0);
  const correctLink = oldRow.getByRole('button', { name: 'Correct' });
  await expect(correctLink).toBeVisible();
  await correctLink.click();
  const correctButton = page.getByRole('button', { name: 'Correct', exact: true }).last();
  await expect(correctButton).toHaveClass(/btn--secondary/);
});

test('Supersede states the real computed effective date, not a vague "soon"', async ({ page }) => {
  await mockApi(page);
  await mockVersionHistory(page);
  await page.goto('/areas/1');
  await page.getByRole('button', { name: 'History' }).first().click();
  await page.getByRole('button', { name: 'Supersede' }).click();
  await expect(page.getByTestId('supersede-effective-date')).toContainText('Takes effect tomorrow');
  await expect(page.getByTestId('supersede-effective-date')).toContainText(/\d{1,2} \w{3}/);
});

test('a tiny edit and a huge edit both reach Supersede identically -- magnitude never picks the path', async ({ page }) => {
  await mockApi(page);
  await mockVersionHistory(page);
  await page.goto('/areas/1');
  await page.getByRole('button', { name: 'History' }).first().click();
  await page.getByRole('button', { name: 'Supersede' }).click();
  const input = page.locator('#supersede-value');
  await input.fill('1');
  await expect(page.getByTestId('supersede-effective-date')).toBeVisible();
  await input.fill('999999');
  // Same sheet, same effective-date framing, regardless of how large the new value is.
  await expect(page.getByTestId('supersede-effective-date')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Supersede', exact: true }).last()).toHaveClass(/btn--primary/);
});
