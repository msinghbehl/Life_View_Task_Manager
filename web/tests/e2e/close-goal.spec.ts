import { expect, test, type Page } from '@playwright/test';
import { mockApi } from './fixtures';
import { mockFitness } from './areaFixtures';
import { setTheme } from './fixtures';

// Ticket 161: closing a dated Goal, a closed Goal reading as closed, and the
// Overdue row leading to the Area page.

const linked = { habits: [], allowances: [], tasks: [] };
const dated = (goal_id: number, name: string, extra: object = {}) => ({
  goal_id, name, area_id: 1, kind: 'dated', status: 'active', pinned: false, countdown: true,
  rung: 'plain', fraction: null, target_date: '2026-12-10', closed_on: null, linked, ...extra,
});

const block = (page: Page, name: string) => page.locator('section.goal', { hasText: name });

async function mockGoals(page: Page, items: object[]) {
  await mockFitness(page, { goals: { items, empty: null }, measures: { items: [], empty: null } });
}

test('Confirm is disabled until a choice, and neither choice is preselected', async ({ page }) => {
  await mockGoals(page, [dated(7, 'Run a race')]);
  await page.goto('/areas/1');
  await block(page, 'Run a race').getByRole('button', { name: 'Close this goal…' }).click();
  const sheet = page.getByRole('dialog');
  await expect(sheet).toContainText('Run a race');
  await expect(sheet).toContainText('Dec 10, 2026');
  await expect(sheet.getByLabel(/Achieved/)).not.toBeChecked();
  await expect(sheet.getByLabel(/Missed/)).not.toBeChecked();
  await expect(sheet).toContainText('Earns this Goal’s XP.');
  await expect(sheet).toContainText('Counts as forgone on Dec 10, 2026; no XP is taken.');
  await expect(sheet).toContainText('This can’t be undone.');
  await expect(sheet.getByRole('button', { name: 'Close goal' })).toBeDisabled();
  await sheet.getByLabel(/Missed/).check();
  await expect(sheet.getByRole('button', { name: 'Close goal' })).toBeEnabled();
});

for (const kind of ['achieved', 'missed'] as const) {
  test(`${kind} posts to /goals/7/${kind}`, async ({ page }) => {
    await mockGoals(page, [dated(7, 'Run a race')]);
    const posted: string[] = [];
    await page.route('**/goals/7/*', async (route) => {
      if (route.request().method() !== 'POST') return route.fallback();
      posted.push(new URL(route.request().url()).pathname);
      return route.fulfill({ json: { ok: true, status: kind } });
    });
    await page.goto('/areas/1');
    await block(page, 'Run a race').getByRole('button', { name: 'Close this goal…' }).click();
    const sheet = page.getByRole('dialog');
    await sheet.getByLabel(kind === 'achieved' ? /Achieved/ : /Missed/).check();
    await sheet.getByRole('button', { name: 'Close goal' }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    expect(posted).toEqual([`/goals/7/${kind}`]);
  });
}

test('a refused close shows the server message and keeps the sheet', async ({ page }) => {
  await mockGoals(page, [dated(7, 'Run a race')]);
  await page.route('**/goals/7/missed', (route) =>
    route.fulfill({ status: 409, json: { detail: 'goal 7 is already marked Achieved' } }),
  );
  await page.goto('/areas/1');
  await block(page, 'Run a race').getByRole('button', { name: 'Close this goal…' }).click();
  const sheet = page.getByRole('dialog');
  await sheet.getByLabel(/Missed/).check();
  await sheet.getByRole('button', { name: 'Close goal' }).click();
  await expect(sheet.getByRole('alert')).toContainText('already marked Achieved');
});

test('Close is offered only on a dated Goal that is still active', async ({ page }) => {
  await mockGoals(page, [
    dated(7, 'Active dated'),
    { ...dated(8, 'Open ended'), kind: 'open_ended', target_date: null },
  ]);
  await page.goto('/areas/1');
  await expect(block(page, 'Active dated').getByRole('button', { name: 'Close this goal…' })).toBeVisible();
  await expect(block(page, 'Open ended').getByRole('button', { name: 'Close this goal…' })).toHaveCount(0);
});

for (const theme of ['light', 'dark'] as const) {
  test(`a closed Goal shows its pill and no Close, countdown or Plan it, ${theme}`, async ({ page }) => {
    await mockGoals(page, [
      dated(7, 'Won goal', { status: 'achieved', closed_on: '2026-11-30' }),
      dated(8, 'Lost goal', { status: 'missed', closed_on: '2026-12-12' }),
    ]);
    await page.goto('/areas/1');
    await setTheme(page, theme);
    await expect(block(page, 'Won goal').locator('.goal__pill')).toHaveText('Achieved · Nov 30, 2026');
    await expect(block(page, 'Lost goal').locator('.goal__pill')).toHaveText('Missed · Dec 12, 2026');
    for (const name of ['Won goal', 'Lost goal']) {
      const b = block(page, name);
      await expect(b.getByRole('button', { name: 'Close this goal…' })).toHaveCount(0);
      await expect(b.getByRole('switch')).toHaveCount(0);
      await expect(b.getByRole('button', { name: 'Plan it' })).toHaveCount(0);
    }
  });
}

test('an Overdue Goal row on Today links to its Area page', async ({ page }) => {
  await mockApi(page, {
    overdueGoals: [{ goal_id: 7, name: 'Run a race', area_id: 3, days_overdue: 5, slips_exhausted: true }],
  });
  await page.goto('/');
  const row = page.getByTestId('alert-zone').getByRole('link', { name: 'Run a race' });
  await expect(row).toHaveAttribute('href', '/areas/3');
});
