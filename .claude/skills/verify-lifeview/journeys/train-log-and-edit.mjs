// Fitness Area -> "Train" -> Start session -> log set 1 with a typed weight and
// an effort, see set 2 inherit reps and weight but not effort, log it, correct
// set 1's weight, remove set 2, Finish, review the finished Session and remove the
// remaining set there.
// Proves: every set carries its own rir, a correction voids the old row and
// writes a replacement at the same set_no with replaces_id, a removal only
// sets voided_at (in an open and in a finished Session), and the sheet takes typed
// digits with no native keyboard input.
//
//   node .claude/skills/verify-lifeview/journeys/train-log-and-edit.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, field, posted, requireNoSessions, seedGym, stepOnChip, type } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const same = (got, want, what) => {
  if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(`${what}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`);
};

await journey(`train-log-and-edit-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  const sets = () =>
    db(`SELECT id, set_no, reps, load, rir, voided_at IS NOT NULL AS voided, replaces_id FROM logged_set ORDER BY id`);
  const d = dialogOf(page);

  await page.goto('/areas');
  await page.getByRole('link', { name: 'Fitness Area' }).click();
  await page.getByRole('link', { name: /^Train/ }).click();
  await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
  await step('preview');
  await Promise.all([posted(page, '/sessions', 'POST'), page.getByRole('button', { name: 'Start session' }).click()]);
  const squat = blockOf(page, 'Goblet Squat');
  await expect(squat).toBeVisible();
  await step('session-open');

  await stepOnChip(squat, 1).click();
  await expect(field(page, 'Reps')).toHaveText('10');
  await expect(field(page, 'Weight')).toHaveText('—');
  await expect(field(page, 'Reps')).toHaveAttribute('aria-pressed', 'true');
  await expect(d.locator('input')).toHaveCount(0);
  await expect(d.getByRole('button', { name: '.', exact: true })).toBeDisabled();
  await type(page, '9');
  await field(page, 'Weight').click();
  await expect(d.getByRole('button', { name: '.', exact: true })).toBeEnabled();
  await type(page, '47.5');
  await expect(field(page, 'Weight')).toHaveText('47.5 lb');
  await d.getByRole('radio', { name: '3+ left' }).click();
  await step('set-1-typed');
  await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
  await expect(squat.getByRole('button', { name: 'Edit set 1: 9 reps at 47.5 lb' })).toContainText('3+');
  await expect(page.getByText(/^Rest \d:\d\d$/)).toBeVisible();
  same(sets().map((s) => [s.set_no, s.reps, s.load, s.rir]), [[1, 9, 475, 3]], 'set 1 row');

  await stepOnChip(squat, 2).click();
  await expect(field(page, 'Reps')).toHaveText('9');
  await expect(field(page, 'Weight')).toHaveText('47.5 lb');
  await expect(d.getByRole('radio', { checked: true })).toHaveCount(0);
  await step('set-2-seeded-effort-unselected');
  await d.getByRole('radio', { name: '1-2 left' }).click();
  await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
  await expect(squat.getByRole('button', { name: 'Edit set 2: 9 reps at 47.5 lb' })).toContainText('1-2');
  same(sets().map((s) => [s.set_no, s.rir]), [[1, 3], [2, 2]], 'each set keeps its own effort');

  await squat.getByRole('button', { name: 'Edit set 1: 9 reps at 47.5 lb' }).click();
  await expect(d).toContainText('Edit set 1');
  await expect(d.getByRole('button', { name: 'Save' })).toBeDisabled();
  await field(page, 'Weight').click();
  await type(page, '50');
  await expect(d.getByRole('button', { name: 'Save' })).toBeEnabled();
  await step('edit-set-1-weight');
  await Promise.all([posted(page, '/sets/', 'PUT'), d.getByRole('button', { name: 'Save' }).click()]);
  await expect(squat.getByRole('button', { name: 'Edit set 1: 9 reps at 50.0 lb' })).toContainText('3+');
  same(
    sets().map((s) => [s.id, s.set_no, s.load, s.rir, s.voided, s.replaces_id]),
    [[1, 1, 475, 3, 1, null], [2, 2, 475, 2, 0, null], [3, 1, 500, 3, 0, 1]],
    'the edit voids the old row and replaces it at the same set_no, keeping its effort',
  );
  await step('after-edit');

  await squat.getByRole('button', { name: 'Edit set 2: 9 reps at 47.5 lb' }).click();
  await d.getByRole('button', { name: 'Remove set' }).click();
  await expect(d.getByRole('button', { name: 'Tap again to remove' })).toBeVisible();
  same(sets().filter((s) => s.voided).length, 1, 'the first tap removes nothing');
  await step('remove-armed');
  await Promise.all([posted(page, '/sets/', 'DELETE'), d.getByRole('button', { name: 'Tap again to remove' }).click()]);
  await expect(squat.getByRole('button', { name: /^Edit set 2:/ })).toHaveCount(0);
  same(sets().filter((s) => s.id === 2).map((s) => s.voided), [1], 'the removed set is voided, not deleted');
  same(sets().length, 3, 'no row was deleted');
  await step('after-remove');

  await page.getByRole('button', { name: 'Finish' }).click();
  await Promise.all([posted(page, '/finish', 'POST'), page.getByRole('button', { name: /^Finish with \d+ sets? not logged\? Tap again$/ }).click()]);
  await expect(page.getByText('Session logged')).toBeVisible();
  await step('session-logged');
  await page.getByRole('link', { name: 'Review or correct this session' }).click();
  await expect(page).toHaveURL(/\/train\/sessions\/\d+$/);
  await expect(page.getByRole('button', { name: 'Edit set 1: 9 reps at 50.0 lb' })).toBeVisible();
  await step('finished-session');
  await page.getByRole('button', { name: 'Edit set 1: 9 reps at 50.0 lb' }).click();
  await expect(d).toContainText('This session is finished.');
  await d.getByRole('button', { name: 'Remove set' }).click();
  await Promise.all([posted(page, '/sets/', 'DELETE'), d.getByRole('button', { name: 'Tap again to remove' }).click()]);
  await expect(page.getByRole('button', { name: 'Add set 1' }).first()).toBeVisible();
  same(sets().filter((s) => s.id === 3).map((s) => s.voided), [1], 'the corrected set is voided in the finished Session');
  same(sets().length, 3, 'still no row deleted');
  await step('after-remove-in-finished');
}, { device, colorScheme: scheme });
