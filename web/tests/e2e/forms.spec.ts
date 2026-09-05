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

test('Tab cycles inside an open sheet and is never frozen by a disabled control', async ({ page }) => {
  // Regression: the sheet's focus-cycling handler calls preventDefault() to
  // take over from the browser, so including a *disabled* control in its
  // focusable list froze Tab entirely -- `.focus()` no-ops on a disabled
  // element while the native move stays blocked. Opened from an Area's
  // today cell the sheet has no pre-selected Allowance, so its submit
  // button starts disabled -- the default state of that path, not an edge
  // case.
  const today = new Date().toISOString().slice(0, 10);
  await mockApi(page, {
    heatmap: { items: [{ date: today, state: 'none' }], empty: null },
  });
  await page.goto('/areas/1');
  await page.getByRole('button', { name: new RegExp(`^${today},`) }).click();

  const save = page.getByRole('button', { name: /save entry/i });
  await expect(save).toBeVisible();
  await expect(save).toBeDisabled();

  const describe = () =>
    page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el ? `${el.tagName}#${el.id || ''}.${el.className || ''}` : 'none';
    });

  // A frozen Tab shows up as two consecutive presses landing on the same
  // element -- checking only for "several distinct elements overall" would
  // miss it, since the freeze happens at the disabled control at the END
  // of the list, after focus has already moved through the ones before it.
  const trail: string[] = [await describe()];
  for (let i = 0; i < 12; i++) {
    await page.keyboard.press('Tab');
    trail.push(await describe());
  }
  const frozenAt = trail.findIndex((el, i) => i > 0 && el === trail[i - 1]);
  expect(frozenAt, `Tab froze on ${trail[frozenAt]} (trail: ${trail.join(' -> ')})`).toBe(-1);

  // Focus must also never escape the open sheet onto the page behind it.
  const escaped = await page.evaluate(() => {
    const sheet = document.querySelector('.sheet');
    return sheet ? !sheet.contains(document.activeElement) : true;
  });
  expect(escaped).toBe(false);
});
