// Ticket 161: an Overdue Goal on Today leads to its Area page, where "Close this goal…" settles it as
// Missed (no preselected choice, confirm disabled until one is made) -> the block reads Missed with
// its date, the Close button and countdown switch are gone, and Today's alert zone no longer lists it.
//
//   node .claude/skills/verify-lifeview/journeys/close-goal.mjs        # needs a fresh `up`
//   LV_DEVICE='iPhone SE' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/close-goal.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { pacific } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const goalName = `Verify close ${Date.now() % 100000}`;
const today = pacific(0);
const target = pacific(9);

await journey(`close-goal-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('goals.py', 'add', goalName, '--area', 'Fitness', '--dated', '--target-date', target,
    '--unit', 'POUNDS', '--measure', 'level', '--start', '215.0', '--target', '200.0');
  const [{ id: goalId }] = db(`SELECT id FROM goal WHERE name = '${goalName}'`);

  await page.goto('/');
  const zone = page.getByTestId('alert-zone');
  await expect(zone).toContainText(goalName);
  await step('today-overdue-row');
  await zone.getByRole('link', { name: goalName }).click();
  await expect(page).toHaveURL(/\/areas\/\d+$/);

  const goal = page.locator('section.goal', { hasText: goalName });
  await expect(goal).toBeVisible();
  await step('area-before-close');
  await goal.getByRole('button', { name: 'Close this goal…' }).click();
  const sheet = page.getByRole('dialog');
  await expect(sheet.getByLabel(/Achieved/)).not.toBeChecked();
  await expect(sheet.getByLabel(/Missed/)).not.toBeChecked();
  await expect(sheet.getByRole('button', { name: 'Close goal' })).toBeDisabled();
  await sheet.getByLabel(/Missed/).check();
  await step('sheet-missed-chosen');
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/goals/${goalId}/missed`) && r.request().method() === 'POST' && r.status() === 200),
    sheet.getByRole('button', { name: 'Close goal' }).click(),
  ]);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(goal.locator('.goal__pill')).toContainText('Missed');
  await expect(goal.getByRole('button', { name: 'Close this goal…' })).toHaveCount(0);
  await expect(goal.getByRole('switch')).toHaveCount(0);
  await step('area-after-close');

  const [row] = db(`SELECT achieved_at, missed_at FROM goal WHERE id = ${goalId}`);
  if (row.achieved_at !== null || row.missed_at !== today) throw new Error(`goal row: ${JSON.stringify(row)}`);

  await page.goto('/');
  await expect(page.getByTestId('alert-zone')).toHaveCount(0);
  await step('today-after-close');
}, { device, colorScheme: scheme });
