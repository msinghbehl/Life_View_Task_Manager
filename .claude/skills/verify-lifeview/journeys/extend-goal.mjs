// Ticket 163 D4: an Overdue Goal is Extended from the Area page's "Close this goal…" sheet. Extend needs
// a new date and a reason (Confirm stays disabled until both), shows "Uses extension 2 of 3 (1 left after this)",
// and on success the Goal leaves Today's alert zone, its target date moves, and the database holds the
// extension (old date, new date, reason) while neither achieved_at nor missed_at is written.
//
//   node .claude/skills/verify-lifeview/journeys/extend-goal.mjs        # needs a fresh `up`
//   LV_DEVICE='iPhone SE' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/extend-goal.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { pacific } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const goalName = `Verify extend ${Date.now() % 100000}`;
const target = pacific(9);
const newDate = pacific(-14);
const reason = 'verify: a slower month';

await journey(`extend-goal-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('goals.py', 'add', goalName, '--area', 'Fitness', '--dated', '--target-date', target,
    '--unit', 'POUNDS', '--measure', 'level', '--start', '215.0', '--target', '200.0');
  const [{ id: goalId }] = db(`SELECT id FROM goal WHERE name = '${goalName}'`);

  await page.goto('/');
  const zone = page.getByTestId('alert-zone');
  await expect(zone).toContainText(goalName);
  await zone.getByRole('link', { name: goalName }).click();
  await expect(page).toHaveURL(/\/areas\/\d+$/);

  const goal = page.locator('section.goal', { hasText: goalName });
  await goal.getByRole('button', { name: 'Close this goal…' }).click();
  const sheet = page.getByRole('dialog');
  await expect(sheet.getByLabel(/Extend/)).toBeEnabled();
  await expect(sheet).toContainText('Uses extension 1 of 3 (2 left after this)');
  await sheet.getByLabel(/Extend/).check();
  const confirm = sheet.getByRole('button', { name: 'Extend goal' });
  await expect(confirm).toBeDisabled();
  await sheet.getByLabel('New target date').fill(newDate);
  await expect(confirm).toBeDisabled();
  await sheet.getByLabel('Reason').fill(reason);
  await expect(confirm).toBeEnabled();
  await step('sheet-extend-filled');
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/goals/${goalId}/extend`) && r.request().method() === 'POST' && r.status() === 200),
    confirm.click(),
  ]);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(goal.getByRole('button', { name: 'Close this goal…' })).toBeVisible();
  await step('area-after-extend');

  const [row] = db(`SELECT achieved_at, missed_at, target_date FROM goal WHERE id = ${goalId}`);
  if (row.achieved_at !== null || row.missed_at !== null || row.target_date !== newDate) {
    throw new Error(`goal row: ${JSON.stringify(row)}`);
  }
  const ext = db(`SELECT old_target_date, new_target_date, reason FROM goal_extension WHERE goal_id = ${goalId}`);
  if (ext.length !== 1 || ext[0].old_target_date !== target || ext[0].new_target_date !== newDate || ext[0].reason !== reason) {
    throw new Error(`extension rows: ${JSON.stringify(ext)}`);
  }

  await page.goto('/');
  await expect(page.getByTestId('alert-zone')).toHaveCount(0);
  await step('today-after-extend');

  await page.goto(`/areas/${db(`SELECT area_id FROM goal WHERE id = ${goalId}`)[0].area_id}`);
  await goal.getByRole('button', { name: 'Close this goal…' }).click();
  await expect(page.getByRole('dialog')).toContainText('Uses extension 2 of 3 (1 left after this)');
  await step('sheet-after-one-extension');
}, { device, colorScheme: scheme });
