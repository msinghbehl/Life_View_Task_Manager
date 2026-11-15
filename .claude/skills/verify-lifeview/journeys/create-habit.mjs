// Areas tab -> Fitness -> "+ Add a Habit" -> fill and save -> "Go to Fitness" -> Today.
// Proves: the Habit and its schedule were written, and BOTH surfaces a user
// returns to list it straight away -- without a reload.
//
//   node .claude/skills/verify-lifeview/journeys/create-habit.mjs [name]
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const name = process.argv[2] ?? `Verify habit ${Date.now() % 100000}`;

await journey(`create-habit-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db }) => {
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: /Areas/ }).click();
  await page.getByRole('link', { name: /^Fitness/ }).first().click();
  await expect(page.getByRole('heading', { name: 'Fitness', level: 1 })).toBeVisible();
  await step('fitness-area');

  await page.getByRole('link', { name: /Add a Habit/ }).click();
  await expect(page.getByTestId('create-entity-form')).toBeVisible();
  await page.getByLabel('Name').fill(name);
  await expect(page.getByLabel('Area')).toHaveValue(/\d+/); // pre-filled from the Area page
  for (const d of ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']) {
    await page.getByRole('group', { name: 'Which days' }).getByRole('button', { name: d }).click();
  }
  await page.getByLabel(/I understand direction, period and schedule/).check();
  await step('form-filled');
  await page.getByRole('button', { name: 'Create habit' }).click();
  await expect(page.getByRole('heading', { name: 'Saved' })).toBeVisible();
  await step('saved');

  const rows = db(`SELECT h.id, a.label AS area, v.schedule_kind, v.weekdays
    FROM habit h JOIN area a ON a.id = h.area_id
    JOIN habit_schedule_version v ON v.habit_id = h.id
    WHERE h.name = '${name.replace(/'/g, "''")}' AND h.deleted_at IS NULL`);
  if (rows.length !== 1 || rows[0].area !== 'Fitness' || rows[0].weekdays !== '0,1,2,3,4,5,6') {
    throw new Error(`habit + schedule rows: ${JSON.stringify(rows)}`);
  }

  // /create is a standalone page with no bottom bar; its exit is "Go to <Area>".
  await page.getByRole('button', { name: 'Go to Fitness' }).click();
  await expect(page.getByRole('heading', { name: 'Fitness', level: 1 })).toBeVisible();
  await step('back-on-fitness');
  await expect(page.getByText(name, { exact: true })).toBeVisible();

  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: /Today/ }).click();
  await expect(page.getByRole('button', { name: `Mark "${name}" done` })).toBeVisible();
  await step('today-lists-habit');
}, { device, colorScheme: scheme });
