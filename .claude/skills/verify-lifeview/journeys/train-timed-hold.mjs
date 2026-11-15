// Card A finished 2 days ago -> /train previews Card B, which holds a Plank (30-60
// seconds) -> Start session -> log a 45 s and a 65 s hold -> edit the second to 70 s ->
// Finish -> the finished Session -> add a 50 s hold you missed.
// Proves ticket 155: a timed hold reads seconds everywhere (the preview and target line
// `3 × 30–60 s`, the sheet's Seconds field, chips `45 s` and `1:05`), the sheet offers no
// effort, a rep exercise on the same Card is untouched, and the real server stores the seconds
// in logged_set.reps with rir NULL on the log, the correction and the Backfill.
// Run it at iPhone SE width and in dark too.
//
//   node .claude/skills/verify-lifeview/journeys/train-timed-hold.mjs
//   LV_SCHEME=dark LV_DEVICE='iPhone SE' node .claude/skills/verify-lifeview/journeys/train-timed-hold.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, field, pacific, posted, requireNoSessions, seedGym, stepOnChip, type } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-timed-hold-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  seed('training.py', '--date', pacific(2), 'open');
  seed('training.py', '--date', pacific(2), 'finish', String(db('SELECT max(id) AS id FROM session')[0].id));
  const d = dialogOf(page);
  const efforts = d.getByRole('radiogroup', { name: 'How many reps were left' });
  const plank = () => blockOf(page, 'Plank');
  const holds = () => db(`SELECT l.set_no, l.reps, l.load, l.rir, l.voided_at IS NOT NULL AS voided, l.replaces_id
    FROM logged_set l JOIN prescribed_set p ON p.id = l.prescribed_set_id JOIN exercise e ON e.id = p.exercise_id
    WHERE e.name = 'Plank' ORDER BY l.id`);

  await page.goto('/train?program_id=1');
  await expect(page.getByText('Full Body B')).toBeVisible();
  await expect(page.locator('li', { hasText: 'Plank' })).toContainText('3 × 30–60 s · bodyweight');
  await expect(page.locator('li', { hasText: 'Plank' })).not.toContainText('reps');
  await step('preview-plank-in-seconds');
  await Promise.all([posted(page, '/sessions', 'POST'), page.getByRole('button', { name: 'Start session' }).click()]);
  await expect(plank().locator('.training-exercise__target')).toHaveText('3 × 30–60 s · bodyweight');
  await expect(blockOf(page, 'Leg Press').locator('.training-exercise__target')).toContainText('3 × 8-10');

  await stepOnChip(plank(), 1).click();
  await expect(field(page, 'Seconds')).toHaveText('1:00');
  await expect(field(page, 'Reps')).toHaveCount(0);
  await expect(efforts).toHaveCount(0);
  await expect(d).toContainText('target 30–60 s');
  await type(page, '45');
  await expect(field(page, 'Seconds')).toHaveText('45 s');
  await step('seconds-sheet-no-effort');
  await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
  await expect(plank().getByRole('button', { name: /^Edit set 1:/ })).toHaveText('45 s');

  await stepOnChip(plank(), 2).click();
  await expect(field(page, 'Seconds')).toHaveText('45 s');
  await type(page, '65');
  await expect(field(page, 'Seconds')).toHaveText('1:05');
  await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
  await expect(plank().getByRole('button', { name: /^Edit set 2:/ })).toHaveText('1:05');
  await step('chips-in-seconds');

  await blockOf(page, 'Leg Press').getByRole('button', { name: '1', exact: true }).click();
  await expect(field(page, 'Reps')).toBeVisible();
  await expect(efforts.getByRole('radio')).toHaveCount(4);
  await d.getByRole('button', { name: 'Cancel' }).click();

  await plank().getByRole('button', { name: /^Edit set 2:/ }).click();
  await expect(efforts).toHaveCount(0);
  await type(page, '70');
  await expect(field(page, 'Seconds')).toHaveText('1:10');
  await Promise.all([posted(page, '/sets/', 'PUT'), d.getByRole('button', { name: 'Save' }).click()]);
  await expect(plank().getByRole('button', { name: /^Edit set 2:/ })).toHaveText('1:10');

  const finish = page.getByRole('button', { name: /^Finish/ });
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await finish.click();
  await Promise.all([posted(page, '/finish', 'POST'), finish.click()]);
  await page.getByRole('link', { name: 'Review or correct this session' }).click();
  await expect(plank().locator('.training-exercise__target')).toHaveText('3 × 30–60 s');
  await plank().getByRole('button', { name: 'Add set 3' }).click();
  await expect(d).toContainText('Backfill');
  await expect(efforts).toHaveCount(0);
  await type(page, '50');
  await step('backfill-seconds-sheet');
  await Promise.all([posted(page, '/sets/backfill', 'POST'), d.getByRole('button', { name: 'Add set' }).click()]);
  await expect(plank().getByRole('button', { name: /^Edit set 3:/ })).toHaveText(/^50 s/);
  await step('finished-plank');

  const rows = holds().map((r) => [r.set_no, r.reps, r.load, r.rir, r.voided, r.replaces_id === null ? null : 'replaces']);
  const want = [[1, 45, 0, null, 0, null], [2, 65, 0, null, 1, null], [2, 70, 0, null, 0, 'replaces'], [3, 50, 0, null, 0, null]];
  if (JSON.stringify(rows) !== JSON.stringify(want)) throw new Error(`Plank logged_set rows: got ${JSON.stringify(rows)}, want ${JSON.stringify(want)}`);
}, { device, colorScheme: scheme });
