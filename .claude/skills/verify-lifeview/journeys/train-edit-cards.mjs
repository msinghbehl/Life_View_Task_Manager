// Ticket 153: edit a Card any time, outside a Session. Card A finished 3 days ago with a
// 30 lb Goblet Squat set, so its next Session opens at 30 lb while the Slot still stores 0
// -> Start session (an open Card A Session) -> the quiet "Edit cards" link -> the open
// banner -> Goblet Squat 8-10 to 10-12 (the next preview keeps 30 lb: the page sends the
// weight it shows) -> Card B's Dumbbell Bicep Curl changed to Hammer Curls (starts over)
// -> Chin-Up added to Card C -> Card C's Cable Crunch removed -> Card B's Calf Press moved
// up. Each write is checked in the DB, and the open Session's prescribed_set and logged_set
// rows never move. Back on /train the open Session still shows 8-10.
//
//   node .claude/skills/verify-lifeview/journeys/train-edit-cards.mjs
//   LV_SCHEME=dark LV_DEVICE='iPhone SE' node .claude/skills/verify-lifeview/journeys/train-edit-cards.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, openSession, posted, requireNoSessions, seedFinishedRound, seedGym } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const frozen = (db) => JSON.stringify([db('SELECT * FROM prescribed_set ORDER BY id'), db('SELECT * FROM logged_set ORDER BY id')]);
const slotOf = (db, card, name) =>
  db(`SELECT s.* FROM slot s JOIN card c ON c.id = s.card_id JOIN exercise e ON e.id = s.exercise_id
      WHERE c.name = '${card}' AND e.name = '${name}' ORDER BY s.id DESC LIMIT 1`)[0];
const row = (page, name) => page.getByRole('button', { name: `Edit ${name}`, exact: true });
const panel = (page, card) => page.getByRole('region', { name: new RegExp(`^${card}`) });

function expectSame(got, want, what) {
  if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(`${what}: ${JSON.stringify({ got, want })}`);
}

await journey(`train-edit-cards-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  seedFinishedRound(seed, db, { aDaysAgo: 3, sets: [['Goblet Squat', 9, 30, 1]] });
  await openSession(page);
  const [{ id: openId }] = db('SELECT id FROM session WHERE finished_at IS NULL');
  const before = frozen(db);
  await step('open-session');

  await page.getByRole('link', { name: 'Edit cards' }).click();
  await expect(page).toHaveURL(/\/train\/program\?program_id=1$/);
  await expect(page.getByRole('note')).toHaveText('A session is open. Changes start with the next one.');
  await expect(row(page, 'Goblet Squat')).toContainText('3 × 8-10 · opens at 30.0 lb');
  await step('editor');

  await row(page, 'Goblet Squat').click();
  let d = dialogOf(page);
  await expect(d.getByLabel('Opens at (lb)')).toHaveValue('30.0');
  await d.getByLabel('Rep low').fill('10');
  await d.getByLabel('Rep high').fill('12');
  await step('rep-range-sheet');
  await Promise.all([posted(page, '/slots/', 'PATCH'), d.getByRole('button', { name: 'Save' }).click()]);
  await expect(d).toHaveCount(0);
  await expect(row(page, 'Goblet Squat')).toContainText('3 × 10-12 · opens at 30.0 lb');
  const squat = slotOf(db, 'Full Body A', 'Goblet Squat');
  expectSame([squat.target_sets, squat.rep_lo, squat.rep_hi, squat.load, squat.seeded_after_session_id], [3, 10, 12, 300, openId], 'squat slot');
  expectSame(frozen(db), before, 'open session after the rep edit');
  await step('after-rep-range');

  await row(page, 'Dumbbell Bicep Curl').click();
  d = dialogOf(page);
  await d.getByRole('button', { name: 'Change exercise (Dumbbell Bicep Curl)' }).click();
  await d.getByLabel('Search exercises').fill('hammer curls');
  const first = d.getByRole('list', { name: 'Exercises' }).getByRole('button').first();
  await expect(first).toHaveAccessibleName(/^Hammer Curls/);
  await first.click();
  await expect(d.getByTestId('slot-starts-over')).toHaveText('Hammer Curls starts over at what you lift.');
  await step('exercise-change-sheet');
  await Promise.all([posted(page, '/slots/', 'PATCH'), d.getByRole('button', { name: 'Save' }).click()]);
  await expect(row(page, 'Hammer Curls')).toBeVisible();
  const hammer = slotOf(db, 'Full Body B', 'Hammer Curls');
  expectSame([hammer.load, hammer.increment, hammer.deleted_at, hammer.position], [0, null, null, 6], 'hammer slot');
  expectSame(frozen(db), before, 'open session after the exercise change');

  await page.getByRole('button', { name: 'Add exercise to Full Body C' }).click();
  d = dialogOf(page);
  await d.getByLabel('Search exercises').fill('chin up');
  const chinUp = d.getByRole('list', { name: 'Exercises' }).getByRole('button').first();
  await expect(chinUp).toHaveAccessibleName(/^Chin-Up/);
  await chinUp.click();
  await expect(d.getByLabel('Sets')).toHaveValue('3');
  await Promise.all([posted(page, '/slots', 'POST'), d.getByRole('button', { name: 'Add Chin-Up' }).click()]);
  await expect(panel(page, 'Full Body C').getByRole('button', { name: 'Edit Chin-Up' })).toBeVisible();
  const chin = slotOf(db, 'Full Body C', 'Chin-Up');
  expectSame([chin.target_sets, chin.rep_lo, chin.rep_hi, chin.load, chin.position, chin.deleted_at], [3, 8, 10, 0, 9, null], 'chin-up slot');
  expectSame(frozen(db), before, 'open session after the add');
  await step('after-add');

  await row(page, 'Cable Crunch').click();
  d = dialogOf(page);
  await d.getByRole('button', { name: 'Remove Cable Crunch' }).click();
  await expect(d.getByTestId('remove-effect')).toHaveText('Full Body C stops doing Cable Crunch. Past sessions keep it.');
  await step('remove-confirm');
  await Promise.all([posted(page, '/slots/', 'DELETE'), d.getByRole('button', { name: 'Remove Cable Crunch' }).click()]);
  await expect(row(page, 'Cable Crunch')).toHaveCount(0);
  if (slotOf(db, 'Full Body C', 'Cable Crunch').deleted_at == null) throw new Error('Cable Crunch was not soft-deleted');
  expectSame(frozen(db), before, 'open session after the remove');

  const b = panel(page, 'Full Body B');
  await Promise.all([posted(page, '/slots/order', 'PUT'), b.getByRole('button', { name: 'Move Calf Press up' }).click()]);
  await expect(b.getByRole('button', { name: /^Edit / }).nth(6)).toHaveAccessibleName('Edit Calf Press');
  expectSame([slotOf(db, 'Full Body B', 'Calf Press').position, slotOf(db, 'Full Body B', 'Hammer Curls').position], [6, 7], 'positions');
  expectSame(frozen(db), before, 'open session after the move');
  await step('after-move');

  await page.getByRole('button', { name: 'Back' }).click();
  await expect(blockOf(page, 'Goblet Squat').locator('.training-exercise__target')).toContainText('3 × 8-10');
  await step('open-session-unchanged');
}, { device, colorScheme: scheme });
