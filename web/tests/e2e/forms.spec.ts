import { test, expect } from '@playwright/test';
import { mockApi, DAY_USD_GAUGE } from './fixtures';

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
  await expect(saveButton).toBeDisabled(); // a weekday schedule with no day picked (ticket 145)
  await expect(page.getByText('Pick at least one day.')).toBeVisible();

  await page.getByRole('button', { name: 'Mon', exact: true }).click();
  await expect(saveButton).toBeEnabled();
  await expect(page.getByText('Pick at least one day.')).toHaveCount(0);
});

test('a times-per-week Habit needs 1 to 7 times before it can save (ticket 145)', async ({ page }) => {
  await mockApi(page);
  await page.goto('/create?kind=habit');
  await page.getByLabel('Name').fill('Stretch');
  await page.getByLabel('Area').selectOption({ label: 'Fitness' });
  await page.getByRole('checkbox').check();
  await page.getByLabel(/schedule kind/i).selectOption('n_per_week');
  const saveButton = page.getByRole('button', { name: /create habit/i });
  await expect(saveButton).toBeEnabled();

  await page.getByLabel('Times per week').fill('0');
  await expect(saveButton).toBeDisabled();
  await expect(page.getByText('Times per week must be 1 to 7.')).toBeVisible();
});

test('an Allowance cannot save without a bound amount (ticket 145)', async ({ page }) => {
  await mockApi(page);
  await page.goto('/create?kind=allowance');
  await page.getByLabel('Name').fill('Allowance 145');
  await page.getByLabel('Area').selectOption({ label: 'Financial' });
  await page.getByRole('checkbox').check();
  const saveButton = page.getByRole('button', { name: /create allowance/i });
  await expect(saveButton).toBeDisabled();
  await expect(page.getByText('Enter the bound amount.')).toBeVisible();

  await page.getByLabel('Bound amount').fill('12.50');
  await expect(saveButton).toBeEnabled();
});

test('a refused save shows the server reason, never a Telegram retry (ticket 145)', async ({ page }) => {
  await mockApi(page);
  await page.route('**/entities', (route) =>
    route.fulfill({ status: 400, json: { detail: 'a Habit named Stretch already exists in Fitness' } }),
  );
  await page.goto('/create?kind=habit');
  await page.getByLabel('Name').fill('Stretch');
  await page.getByLabel('Area').selectOption({ label: 'Fitness' });
  await page.getByRole('checkbox').check();
  await page.getByRole('button', { name: 'Mon', exact: true }).click();
  await page.getByRole('button', { name: /create habit/i }).click();

  const alert = page.getByRole('alert');
  await expect(alert).toContainText("Couldn't save: a Habit named Stretch already exists in Fitness");
  await expect(alert).not.toContainText('Telegram');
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
  await mockApi(page, { gauges: DAY_USD_GAUGE });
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
  await mockApi(page, { gauges: DAY_USD_GAUGE });
  await page.goto('/');
  await page.locator('.gauge-row__add').first().click();
  await page.locator('#log-entry-amount').fill('not-a-number');
  await page.getByRole('button', { name: /save entry/i }).click();
  await expect(page.locator('.field__error')).toBeVisible();
});

test('LogEntry sends the raw typed amount, so the server scales it exactly once', async ({
  page,
}) => {
  // Regression (ticket 72): the sheet sent `parseAmount`'s ALREADY-SCALED
  // integer to a route that scales again, so `$33` was stored as 330000 —
  // $3,300.00 — and re-typing it as "33.00" reproduced it exactly, because
  // both spellings scale to the same wrong number.
  //
  // ⚠️ Asserting on the mock's *response* could never catch this: the mock
  // accepts whatever it is sent. Only the request BODY carries the bug, so
  // that is what this reads — and it then applies the server's own rule to
  // it (USD scales by 100, `core/units.py`) and checks the cents that would
  // actually be stored. Asserting the literal string "33" would pass for a
  // client that sent "33" and a server that didn't scale; this asserts the
  // contract the two halves have to agree on.
  await mockApi(page, { gauges: DAY_USD_GAUGE });
  const sent = page.waitForRequest(
    (r) => r.url().includes('/entries') && r.method() === 'POST',
  );
  await page.goto('/');
  await page.locator('.gauge-row__add').first().click();
  await page.locator('#log-entry-amount').fill('33');
  await page.getByRole('button', { name: /save entry/i }).click();

  const body = JSON.parse((await sent).postData() ?? '{}');
  const centsTheServerWouldStore = Math.round(Number(body.amount) * 100);
  expect(centsTheServerWouldStore).toBe(3300); // $33.00, not $3,300.00
  await page.waitForLoadState('networkidle'); // the save's refetches, while the mocks are still registered
});

test('Tab cycles inside an open sheet and is never frozen by a disabled control', async ({ page }) => {
  // Regression: the sheet's focus-cycling handler calls preventDefault() to
  // take over from the browser, so including a *disabled* control in its
  // focusable list froze Tab entirely -- `.focus()` no-ops on a disabled
  // element while the native move stays blocked. Opened from an Area's
  // today cell the sheet has no pre-selected Allowance, so its submit
  // button starts disabled -- the default state of that path, not an edge
  // case.
  // ⚠️ Pacific, not `toISOString()`. The app's own `todayIso()` is
  // Pacific (LVTM-0008, fixed in ticket 56), and `AreaPage` only opens the
  // sheet for `day.date === todayIso()`. A UTC date made this test ask for
  // TOMORROW's cell every evening after 5pm Pacific, so it passed all
  // morning and failed all night — the very defect ticket 56 fixed, living
  // inside the test that guards against it.
  const today = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/Los_Angeles',
  }).format(new Date());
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
