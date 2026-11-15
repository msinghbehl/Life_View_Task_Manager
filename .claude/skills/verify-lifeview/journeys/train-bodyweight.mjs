// Preview -> Start session -> Hanging Leg Raise (library equipment "body only") and
// Standing Calf Raises (a machine, nothing lifted yet).
// Proves ticket 144: load 0 reads "bodyweight" where the server says so and stays
// "weight TBD" / "pick your weight" where it is unknown; the sheet shows "Bodyweight" at
// 0 and "BW + 10 lb" once weighted; a 0 logged on the machine turns its line to
// "bodyweight". DB proof: logged_set.load is 100 (10 lb scaled) and 0.
//
//   node .claude/skills/verify-lifeview/journeys/train-bodyweight.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, field, openSession, posted, requireNoSessions, seedGym, stepOnChip, type } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-bodyweight-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  const d = dialogOf(page);

  await page.goto('/train?program_id=1');
  await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
  await expect(page.locator('li', { hasText: 'Hanging Leg Raise' }).getByText('3 × 10-15 · bodyweight')).toBeVisible();
  await expect(page.locator('li', { hasText: 'Standing Calf Raises' }).getByText('weight TBD')).toBeVisible();
  await step('preview');

  await openSession(page);
  const hanging = blockOf(page, 'Hanging Leg Raise');
  const calf = blockOf(page, 'Standing Calf Raises');
  await expect(hanging.getByText('3 × 10-15 · bodyweight')).toBeVisible();
  await expect(hanging.getByText('pick your weight')).toHaveCount(0);
  await expect(calf.getByText('3 × 12-15 · calibrating until')).toBeVisible();
  await expect(calf.getByText('bodyweight')).toHaveCount(0);
  await step('session-open');

  await stepOnChip(hanging, 1).click();
  await expect(field(page, 'Weight')).toHaveText('Bodyweight');
  await expect(d.getByText('Pick a weight you finish with')).toHaveCount(0);
  await step('hanging-sheet-bodyweight');
  await field(page, 'Weight').click();
  await type(page, '10');
  await expect(field(page, 'Weight')).toHaveText('BW + 10 lb');
  await step('hanging-sheet-bw-plus-10');
  await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
  await expect(hanging.getByText('3 × 10-15 @ BW + 10.0 lb')).toBeVisible();
  await step('hanging-logged-weighted');

  await stepOnChip(calf, 1).click();
  await expect(field(page, 'Weight')).toHaveText('—');
  await expect(d.getByText('Pick a weight you finish with 2–3 reps left. Enter 0 for bodyweight.')).toBeVisible();
  await step('calf-sheet-unknown-cue');
  await field(page, 'Weight').click();
  await type(page, '0');
  await expect(field(page, 'Weight')).toHaveText('Bodyweight');
  await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
  await expect(calf.getByText('3 × 12-15 · bodyweight')).toBeVisible();
  await expect(calf.getByText('pick your weight')).toHaveCount(0);
  await step('calf-logged-at-zero');

  const rows = db(`SELECT e.name, l.reps, l.load FROM logged_set l JOIN prescribed_set p ON p.id = l.prescribed_set_id
    JOIN exercise e ON e.id = p.exercise_id ORDER BY l.id`);
  const loads = Object.fromEntries(rows.map((r) => [r.name, r.load]));
  if (loads['Hanging Leg Raise'] !== 100 || loads['Standing Calf Raises'] !== 0 || rows.length !== 2) {
    throw new Error(`logged_set: ${JSON.stringify(rows)}`);
  }
}, { device, colorScheme: scheme });
