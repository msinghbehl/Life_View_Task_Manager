// Seed a Goal and an open Task in Fitness -> Areas -> Fitness -> link the Task from the
// Goal block -> it shows inside the Goal with its due date, and one live goal_link row exists.
//
//   node .claude/skills/verify-lifeview/journeys/link-task-to-goal.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const n = Date.now() % 100000;
const goalName = `Verify goal ${n}`;
const body = `Verify linked task ${n}`;

await journey(`link-task-to-goal-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('goals.py', 'add', goalName, '--area', 'Fitness', '--open-ended');
  seed('tasks.py', 'add', body, '--area', 'Fitness', '--due', '2030-01-01');

  await page.goto('/areas');
  await page.getByRole('link', { name: /Fitness/ }).first().click();
  const goal = page.locator('section.goal', { hasText: goalName });
  await expect(goal).toBeVisible();
  await step('before-link');

  await goal.getByRole('button', { name: /\+ Link a habit/ }).click();
  const sheet = page.getByRole('dialog');
  await sheet.getByRole('checkbox', { name: new RegExp(body) }).check();
  await step('sheet-ticked');
  await Promise.all([
    page.waitForResponse((r) => /\/goals\/\d+\/links$/.test(r.url()) && r.request().method() === 'POST'),
    sheet.getByRole('button', { name: 'Save links' }).click(),
  ]);

  const row = goal.locator('.area-row', { hasText: body });
  await expect(row).toBeVisible();
  await expect(row.locator('.num')).toHaveText(/2030-01-01/);
  await step('after-link');

  const rows = db(
    `SELECT l.entity_kind, l.entity_id, i.body FROM goal_link_live l JOIN item i ON i.id = l.entity_id WHERE l.entity_kind = 'task' AND i.body = '${body}'`,
  );
  if (rows.length !== 1 || rows[0].entity_kind !== 'task') throw new Error(`goal_link: ${JSON.stringify(rows)}`);
}, { device, colorScheme: scheme });
