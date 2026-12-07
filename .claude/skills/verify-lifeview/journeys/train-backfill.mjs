// Card A finished 4 days ago with ONE Goblet Squat set (9 x 30 lb) -> /train previews
// 30.0 lb -> "Last session" -> Add set 2 and Add set 3 at 40 lb -> the chips wear the
// "added later" mark -> Back -> the preview now opens at 40.0 lb.
// Proves ticket 149: a finished Session takes a Backfill from its own page, the row is
// stamped `logged_at` after `finished_at` (set 1 before it), it is a plain append (a
// Backfill, not a replacement), and the next weights re-fold from it.
//
//   node .claude/skills/verify-lifeview/journeys/train-backfill.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, field, posted, seedFinishedRound, seedGym, type } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-backfill-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  const aId = seedFinishedRound(seed, db, { aDaysAgo: 4, sets: [['Goblet Squat', 9, 30, 1]] });
  const d = dialogOf(page);
  const preview = (lb) => expect(page.locator('li', { hasText: 'Goblet Squat' })).toContainText(`3 × 8-10 @ ${lb} lb`);

  await page.goto('/train?program_id=1');
  await preview('30.0');
  await step('preview-before-backfill');
  await page.getByRole('link', { name: /^Last session · / }).click();
  await expect(page).toHaveURL(new RegExp(`/train/sessions/${aId}$`));
  const squat = blockOf(page, 'Goblet Squat');
  await expect(squat.getByRole('button', { name: 'Edit set 1: 9 reps at 30.0 lb' })).toBeVisible();
  await expect(squat.getByRole('button', { name: 'Add set 2' })).toBeVisible();
  await step('finished-session-with-add-set-chips');

  await squat.getByRole('button', { name: 'Add set 2' }).click();
  await expect(d.getByText('Backfill', { exact: true })).toBeVisible();
  await expect(d).toContainText("Adding a set you did but didn't log. This can only raise the day.");
  await field(page, 'Weight').click();
  await type(page, '40');
  await step('backfill-banner');
  await Promise.all([posted(page, '/sets/backfill', 'POST'), d.getByRole('button', { name: 'Add set', exact: true }).click()]);
  await expect(squat.getByRole('button', { name: 'Edit set 2: 9 reps at 40.0 lb, added later' })).toBeVisible();

  await squat.getByRole('button', { name: 'Add set 3' }).click();
  await Promise.all([posted(page, '/sets/backfill', 'POST'), d.getByRole('button', { name: 'Add set', exact: true }).click()]);
  await expect(squat.getByRole('button', { name: 'Edit set 3: 9 reps at 40.0 lb, added later' })).toBeVisible();
  await expect(squat.getByRole('button', { name: 'Edit set 1: 9 reps at 30.0 lb' })).toBeVisible();
  await step('after-backfill');

  const rows = db(
    `SELECT l.set_no, l.load, l.source, l.voided_at IS NOT NULL AS voided, l.replaces_id,
            l.logged_at > s.finished_at AS later, l.logged_at IS NOT NULL AS stamped
     FROM logged_set l JOIN session s ON s.id = l.session_id
     WHERE l.session_id = ${aId} AND l.prescribed_set_id =
       (SELECT prescribed_set_id FROM logged_set WHERE session_id = ${aId} ORDER BY id LIMIT 1) ORDER BY l.id`,
  );
  const shape = rows.map((r) => [r.set_no, r.load, r.source, r.voided, r.replaces_id, r.stamped, r.later]);
  const want = [[1, 300, 'script', 0, null, 1, 0], [2, 400, 'web', 0, null, 1, 1], [3, 400, 'web', 0, null, 1, 1]];
  if (JSON.stringify(shape) !== JSON.stringify(want)) throw new Error(`logged_set rows: ${JSON.stringify(rows)}`);

  await page.getByRole('button', { name: 'Back' }).click();
  await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
  await preview('40.0');
  await step('preview-after-backfill');
}, { device, colorScheme: scheme });
