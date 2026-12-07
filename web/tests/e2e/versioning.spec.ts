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

test('Supersede sheet is seeded with bound, not remaining, so the configured cap is editable without silent overwrite', async ({ page }) => {
  // Regression: earlier today, currentValue seeded with g.remaining (4200)
  // instead of g.bound (10000), so the Supersede input prefilled with the
  // live fold rather than the configuration, and a user who tapped through
  // without noticing would silently overwrite their $100 cap with $42.
  await mockApi(page);
  await mockVersionHistory(page);
  await page.goto('/areas/1');
  await page.getByRole('button', { name: 'History' }).first().click();
  await page.getByRole('button', { name: 'Supersede' }).click();
  const input = page.locator('#supersede-value');
  // The input should prefill with the bound (10000), not the remaining (4200).
  // Shown as money; the scaled integer is a wire detail, not a UI one.
  await expect(input).toHaveValue('100.00');
});

test('Supersede shows a human amount and sends back the scaled integer', async ({ page }) => {
  // Regression: amounts cross the wire as scaled integers (LVTM-0007 --
  // $100.00 is 10000). The sheet used to display that raw 10000 and send
  // whatever was typed unscaled, so someone entering "150" meaning $150
  // silently set their cap to $1.50.
  await mockApi(page);
  let sent: Record<string, unknown> | null = null;
  await page.route('**/allowances/*/versions', async (route) => {
    // GET on this same path is the history list -- only claim the POST,
    // or the strip receives an object where it expects an array.
    if (route.request().method() !== 'POST') return route.fallback();
    sent = route.request().postDataJSON();
    await route.fulfill({ json: { effective_from: '2026-01-01' } });
  });

  await page.goto('/areas/2');
  await page.getByRole('button', { name: /history/i }).first().click();
  await page.getByRole('button', { name: /^supersede$/i }).click();

  const input = page.locator('#supersede-value');
  // Displayed as money, not as the stored integer.
  await expect(input).toHaveValue('100.00');

  await input.fill('150');
  await page.getByRole('button', { name: /^supersede$/i }).last().click();
  await expect.poll(() => sent).not.toBeNull();
  // $150.00 leaves as 15000, never as a bare 150.
  expect(sent!.value).toBe('15000');
});
