// Card A finished 4 days ago (Goblet Squat 9 x 40 lb then 9 x 30 lb) -> /train preview
// opens that Card at 40.0 lb -> "Last session" -> correct set 1 to 45 lb -> Back ->
// the preview now opens at 45.0 lb.
// Proves ticket 141 D5: a finished Session is reachable from the preview, its empty
// chips are Backfill buttons (ticket 149), not Correction ones, the sheet says the edit is a
// Correction, Save voids the old row and writes a replacement at the same set_no, and
// the next weights re-fold from the corrected set.
//
//   node .claude/skills/verify-lifeview/journeys/train-correct-finished.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, field, posted, seedFinishedRound, seedGym, type } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-correct-finished-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  const aId = seedFinishedRound(seed, db, {
    aDaysAgo: 4,
    sets: [['Goblet Squat', 9, 40, 3], ['Goblet Squat', 9, 30, 1]],
  });
  const d = dialogOf(page);
  const preview = (lb) => expect(page.locator('li', { hasText: 'Goblet Squat' })).toContainText(`3 × 8-10 @ ${lb} lb`);

  await page.goto('/train?program_id=1');
  await preview('40.0');
  await step('preview-before-correction');
  await page.getByRole('link', { name: /^Last session · / }).click();
  await expect(page).toHaveURL(new RegExp(`/train/sessions/${aId}$`));
  const squat = blockOf(page, 'Goblet Squat');
  await expect(squat.getByRole('button', { name: 'Edit set 2: 9 reps at 30.0 lb' })).toBeVisible();
  await expect(squat.getByRole('button', { name: 'Add set 3' })).toBeVisible();
  await expect(squat.getByRole('button', { name: '3', exact: true })).toHaveCount(0);
  await step('finished-session');

  await squat.getByRole('button', { name: 'Edit set 1: 9 reps at 40.0 lb' }).click();
  await expect(d).toContainText('This session is finished. Saving changes the record and re-works your next weights.');
  await expect(d.getByRole('button', { name: 'Save' })).toBeDisabled();
  await field(page, 'Weight').click();
  await type(page, '45');
  await step('correction-banner');
  await Promise.all([posted(page, '/sets/', 'PUT'), d.getByRole('button', { name: 'Save' }).click()]);
  await expect(squat.getByRole('button', { name: 'Edit set 1: 9 reps at 45.0 lb' })).toBeVisible();
  await step('after-correction');

  const rows = db(
    `SELECT id, set_no, load, rir, voided_at IS NOT NULL AS voided, replaces_id FROM logged_set
     WHERE session_id = ${aId} AND prescribed_set_id = (SELECT prescribed_set_id FROM logged_set WHERE session_id = ${aId} ORDER BY id LIMIT 1) ORDER BY id`,
  );
  const shape = rows.map((r) => [r.set_no, r.load, r.rir, r.voided, r.replaces_id === null ? null : 'replaces']);
  const want = [[1, 400, 3, 1, null], [2, 300, 1, 0, null], [1, 450, 3, 0, 'replaces']];
  if (JSON.stringify(shape) !== JSON.stringify(want)) throw new Error(`logged_set rows: ${JSON.stringify(rows)}`);
  if (rows[2].replaces_id !== rows[0].id) throw new Error(`the replacement must point at the voided row: ${JSON.stringify(rows)}`);

  await page.getByRole('button', { name: 'Back' }).click();
  await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
  await preview('45.0');
  await step('preview-after-correction');
}, { device, colorScheme: scheme });
