// Seed a Task due today -> Today -> mark it done.
// Proves ticket 73's promise: the row turns Done in place, with no reload,
// and the item is stored done.
//
//   node .claude/skills/verify-lifeview/journeys/complete-task.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const body = `Verify task ${Date.now() % 100000}`;
const todayPacific = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Los_Angeles' }).format(new Date());

await journey(`complete-task-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('tasks.py', 'add', body, '--area', 'Work', '--due', todayPacific);

  await page.goto('/');
  const check = page.getByRole('button', { name: `Mark "${body}" done` });
  await expect(check).toBeVisible();
  await step('before');

  await check.click();
  const row = page.locator('li.task-row', { hasText: body });
  await expect(row).toHaveAttribute('data-done', 'yes');
  await expect(row.getByLabel('Done')).toBeVisible();
  await step('after-complete');

  const rows = db(`SELECT status FROM item WHERE body = '${body}'`);
  if (rows.length !== 1 || !/done/i.test(rows[0].status)) throw new Error(`item row: ${JSON.stringify(rows)}`);
}, { device, colorScheme: scheme });
