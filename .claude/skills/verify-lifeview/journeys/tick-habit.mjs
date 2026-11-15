// Seed a daily Habit -> Today -> tick it -> reload -> un-tick it.
// Proves: a tick writes exactly one live habit_completion for today with
// source 'web', survives a reload, and un-ticking voids it (never deletes).
//
//   node .claude/skills/verify-lifeview/journeys/tick-habit.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const name = `Tick habit ${Date.now() % 100000}`;

await journey(`tick-habit-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('habits.py', 'add', name, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun');
  const [{ id }] = db(`SELECT id FROM habit WHERE name = '${name}'`);
  const completions = () =>
    db(`SELECT completed_on, source, voided_at FROM habit_completion WHERE habit_id = ${id} ORDER BY id`);

  await page.goto('/');
  const tick = page.getByRole('button', { name: `Mark "${name}" done` });
  await expect(tick).toBeVisible();
  await step('before-tick');

  // Wait for the write's own response: the button flips optimistically,
  // so the UI alone would race the DB check.
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && r.url().includes(`/habits/${id}/`) && r.ok()),
    tick.click(),
  ]);
  const untick = page.getByRole('button', { name: `Un-mark "${name}" done` });
  await expect(untick).toHaveAttribute('aria-pressed', 'true');
  await step('after-tick');
  let rows = completions();
  if (rows.length !== 1 || rows[0].voided_at !== null || rows[0].source !== 'web') {
    throw new Error(`after tick: ${JSON.stringify(rows)}`);
  }

  await page.reload();
  await expect(untick).toBeVisible();
  await step('after-reload');

  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'DELETE' && r.url().includes(`/habits/${id}/`) && r.ok()),
    untick.click(),
  ]);
  await expect(page.getByRole('button', { name: `Mark "${name}" done` })).toHaveAttribute('aria-pressed', 'false');
  await step('after-untick');
  rows = completions();
  if (rows.length !== 1 || rows[0].voided_at === null) {
    throw new Error(`after un-tick, expected the one row voided (soft-delete): ${JSON.stringify(rows)}`);
  }
}, { device, colorScheme: scheme });
