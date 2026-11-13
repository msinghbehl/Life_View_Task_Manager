// Fitness Area -> "Train" -> Start session -> log four sets, one with each
// effort (Failed, 0-1 left, 1-2 left, 3+ left), two on Goblet Squat and two on
// Lying Leg Curls.
// Proves (ticket 151): the sheet offers four efforts in one radiogroup, each
// lands in logged_set.rir as its own code (0, 1, 2, 3, hardest first), and each
// chip shows its own mark. Run it at iPhone SE width too.
//
//   node .claude/skills/verify-lifeview/journeys/train-four-efforts.mjs
//   LV_SCHEME=dark LV_DEVICE='iPhone SE' node .claude/skills/verify-lifeview/journeys/train-four-efforts.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, field, posted, requireNoSessions, seedGym, stepOnChip, type } from '../scripts/train.mjs';

const EFFORTS = [
  ['Goblet Squat', 1, 'Failed', 'F'],
  ['Goblet Squat', 2, '0-1 left', '0-1'],
  ['Lying Leg Curls', 1, '1-2 left', '1-2'],
  ['Lying Leg Curls', 2, '3+ left', '3+'],
];

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-four-efforts-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  const d = dialogOf(page);

  await page.goto('/areas');
  await page.getByRole('link', { name: 'Fitness Area' }).click();
  await page.getByRole('link', { name: /^Train/ }).click();
  await Promise.all([posted(page, '/sessions', 'POST'), page.getByRole('button', { name: 'Start session' }).click()]);
  await expect(blockOf(page, 'Goblet Squat')).toBeVisible();

  for (const [exercise, n, label, mark] of EFFORTS) {
    const block = blockOf(page, exercise);
    await stepOnChip(block, n).click();
    const radios = d.getByRole('radiogroup', { name: 'How many reps were left' }).getByRole('radio');
    await expect(radios).toHaveText(['Failed', '0-1 left', '1-2 left', '3+ left']);
    await expect(d.getByRole('radio', { checked: true })).toHaveCount(0);
    await field(page, 'Weight').click();
    await type(page, '20');
    await d.getByRole('radio', { name: label }).click();
    await expect(d.getByRole('radio', { name: label })).toBeChecked();
    await step(`${exercise.split(' ')[0].toLowerCase()}-set-${n}-${mark}`);
    await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
    await expect(block.getByRole('button', { name: new RegExp(`^Edit set ${n}:`) })).toContainText(mark);
  }
  await step('four-chips');

  const rows = db(`SELECT e.name, l.set_no, l.load, l.rir FROM logged_set l
    JOIN prescribed_set p ON p.id = l.prescribed_set_id JOIN exercise e ON e.id = p.exercise_id
    WHERE l.voided_at IS NULL ORDER BY l.id`);
  const got = JSON.stringify(rows.map((r) => [r.name, r.set_no, r.load, r.rir]));
  const want = JSON.stringify([
    ['Goblet Squat', 1, 200, 0], ['Goblet Squat', 2, 200, 1],
    ['Lying Leg Curls', 1, 200, 2], ['Lying Leg Curls', 2, 200, 3],
  ]);
  if (got !== want) throw new Error(`logged_set: got ${got}, want ${want}`);
}, { device, colorScheme: scheme });
