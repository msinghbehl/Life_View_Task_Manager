// Ticket 176: cardio logging, end to end. A user-added cardio Exercise is seeded through
// the API (`POST /exercises/cardio`, the precondition) -> the Card editor adds it to Full
// Body A as a cardio Slot (Zone 2, 25-35 min) -> Start session freezes it as a
// prescribed_bout -> the Bout sheet logs 32:05, Zone 3 (not the prescribed 2), 3.36 mi,
// 141 bpm -> Log cardio logs a standalone Rowing, Stationary Bout two days ago. The DB
// holds both bout rows in seconds and metres with the picked Zone, and the standalone
// Bout moves no habit_completion. Ticket 177: a second Bout of 36:00 in Zone 2 reaches the
// top of 25-35 min, Finish's receipt says so, and once the ring comes back to Card A the
// preview and the frozen prescribed_bout both open at 30-40 min. Ticket 178: a standalone
// 30 min Outdoor Run yesterday is the bar, so the 36 min Bout is a Gain on the receipt (the
// 32:05 one, in Zone 3, is not), and the standalone Bout itself, with no bar, has no Gain note.
//
//   node .claude/skills/verify-lifeview/journeys/train-cardio.mjs
//   LV_SCHEME=dark LV_DEVICE='iPhone SE' node .claude/skills/verify-lifeview/journeys/train-cardio.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { dialogOf, openSession, posted, requireNoSessions, seedGym, pacific } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

function expectSame(got, want, what) {
  if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(`${what}: ${JSON.stringify({ got, want })}`);
}

await journey(`train-cardio-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  const added = await page.request.post('/exercises/cardio', { data: { name: 'Outdoor Run', equipment: null } });
  if (added.status() !== 201) throw new Error(`seeding the cardio exercise: ${added.status()} ${await added.text()}`);
  const { id: runId } = await added.json();
  expectSame(db(`SELECT kind, added_by FROM exercise WHERE id = ${runId}`), [{ kind: 'cardio', added_by: 'user' }], 'seeded exercise');

  await page.goto('/train/program?program_id=1');
  await page.getByRole('button', { name: 'Add cardio to Full Body A' }).click();
  let d = dialogOf(page);
  await d.getByLabel('Search exercises').fill('outdoor run');
  await d.getByRole('list', { name: 'Exercises' }).getByRole('button', { name: /^Outdoor Run/ }).click();
  await d.getByLabel('Notes').fill('Easy, nose breathing');
  await step('cardio-slot-sheet');
  await Promise.all([posted(page, '/cardio-slots', 'POST'), d.getByRole('button', { name: 'Add Outdoor Run' }).click()]);
  await expect(page.getByRole('button', { name: 'Edit Outdoor Run' })).toContainText('Zone 2 · 25–35 min');
  expectSame(
    db(`SELECT c.name AS card, s.exercise_id, s.min_lo, s.min_hi, s.zone, s.increment, s.notes, s.deleted_at
        FROM cardio_slot s JOIN card c ON c.id = s.card_id`),
    [{ card: 'Full Body A', exercise_id: runId, min_lo: 25, min_hi: 35, zone: 2, increment: null, notes: 'Easy, nose breathing', deleted_at: null }],
    'cardio_slot',
  );
  await step('editor-with-cardio');

  await openSession(page);
  const run = page.locator('.training-exercise', { has: page.locator('.training-exercise__name', { hasText: 'Outdoor Run' }) });
  await expect(run.locator('.training-exercise__target')).toHaveText('Zone 2 · 25–35 min');
  await run.getByRole('button', { name: 'Log Outdoor Run' }).click();
  d = dialogOf(page);
  await expect(d.getByRole('radio', { name: 'Zone 2' })).toHaveAttribute('aria-checked', 'true');
  await d.getByLabel('Minutes').fill('32');
  await d.getByLabel('Seconds').fill('5');
  await d.getByRole('radio', { name: 'Zone 3' }).click();
  await d.getByLabel('Distance (mi)').fill('3.36');
  await d.getByLabel('Avg HR (bpm)').fill('141');
  await step('bout-sheet');
  await Promise.all([posted(page, '/bouts', 'POST'), d.getByRole('button', { name: 'Log bout' }).click()]);
  await expect(run.getByRole('button', { name: 'Edit bout 32:05 min · 3.36 mi · Zone 3 · 141 bpm' })).toBeVisible();
  const [session] = db('SELECT id, occurred_on FROM session WHERE finished_at IS NULL');
  expectSame(
    db(`SELECT b.session_id, b.exercise_id, b.performed_on, b.duration_s, b.distance_m, b.zone, b.avg_hr, b.source, p.zone AS prescribed_zone
        FROM bout b JOIN prescribed_bout p ON p.id = b.prescribed_bout_id`),
    [{ session_id: session.id, exercise_id: runId, performed_on: session.occurred_on, duration_s: 1925, distance_m: 5407, zone: 3, avg_hr: 141, source: 'web', prescribed_zone: 2 }],
    'session bout',
  );
  await step('bout-logged');

  const habitsBefore = db('SELECT * FROM habit_completion ORDER BY id');
  const twoDaysAgo = pacific(2);
  await page.getByRole('button', { name: 'Log cardio' }).click();
  d = dialogOf(page);
  await d.getByLabel('Search exercises').fill('rowing');
  await d.getByRole('list', { name: 'Exercises' }).getByRole('button', { name: /^Rowing, Stationary/ }).click();
  await d.getByLabel('Date').fill(twoDaysAgo);
  await d.getByLabel('Minutes').fill('20');
  await d.getByLabel('Distance (mi)').fill('2.5');
  await step('standalone-sheet');
  await Promise.all([posted(page, '/bouts', 'POST'), d.getByRole('button', { name: 'Log bout' }).click()]);
  await expect(page.getByRole('list', { name: 'Recent cardio' })).toContainText('20 min · 2.50 mi · Zone 2');
  expectSame(
    db(`SELECT b.session_id, b.prescribed_bout_id, e.name, b.performed_on, b.duration_s, b.distance_m, b.zone, b.avg_hr
        FROM bout b JOIN exercise e ON e.id = b.exercise_id WHERE b.session_id IS NULL`),
    [{ session_id: null, prescribed_bout_id: null, name: 'Rowing, Stationary', performed_on: twoDaysAgo, duration_s: 1200, distance_m: 4023, zone: 2, avg_hr: null }],
    'standalone bout',
  );
  expectSame(db('SELECT * FROM habit_completion ORDER BY id'), habitsBefore, 'habit_completion after the standalone bout');
  await step('standalone-logged');

  await page.getByRole('button', { name: 'Log cardio' }).click();
  d = dialogOf(page);
  await d.getByLabel('Search exercises').fill('outdoor run');
  await d.getByRole('list', { name: 'Exercises' }).getByRole('button', { name: /^Outdoor Run/ }).click();
  await d.getByLabel('Date').fill(pacific(1));
  await d.getByLabel('Minutes').fill('30');
  await Promise.all([posted(page, '/bouts', 'POST'), d.getByRole('button', { name: 'Log bout' }).click()]);
  const runRow = page.getByRole('list', { name: 'Recent cardio' }).getByRole('listitem').filter({ hasText: 'Outdoor Run' });
  await expect(runRow).toContainText('30 min · Zone 2');
  await expect(runRow.locator('.cardio-recent__gain')).toHaveCount(0);

  await run.getByRole('button', { name: 'Log Outdoor Run' }).click();
  d = dialogOf(page);
  await d.getByLabel('Minutes').fill('36');
  await Promise.all([posted(page, '/bouts', 'POST'), d.getByRole('button', { name: 'Log bout' }).click()]);
  await expect(run.getByRole('button', { name: 'Edit bout 36 min · Zone 2' })).toBeVisible();
  const finish = page.getByRole('button', { name: /^Finish/ });
  await finish.click();
  await Promise.all([posted(page, `/sessions/${session.id}/finish`, 'POST'), finish.click()]);
  await expect(page.locator('.session-cardio')).toHaveText('Outdoor Run: top reached in Zone 2 — next 30–40 min');
  await expect(page.locator('.session-cardio-gain')).toHaveText('Gain: Outdoor Run 36 min · Zone 2');
  await step('cardio-receipt');

  for (let n = 0; n < 2; n += 1) {
    seed('training.py', '--date', session.occurred_on, 'open');
    seed('training.py', '--date', session.occurred_on, 'finish', String(db('SELECT max(id) AS id FROM session')[0].id));
  }
  await page.goto('/train?program_id=1');
  const next = page.getByRole('region', { name: 'Next up' });
  await expect(next.locator('.training-preview__card')).toHaveText('Full Body A');
  await expect(next.getByRole('listitem').last()).toHaveText('Outdoor RunZone 2 · 30–40 min');
  await step('preview-progressed');
  await openSession(page);
  expectSame(
    db(`SELECT p.min_lo, p.min_hi, p.zone FROM prescribed_bout p JOIN session s ON s.id = p.session_id
        WHERE s.finished_at IS NULL AND s.deleted_at IS NULL`),
    [{ min_lo: 30, min_hi: 40, zone: 2 }],
    'next prescribed_bout',
  );
  await expect(run.locator('.training-exercise__target')).toHaveText('Zone 2 · 30–40 min');
  await step('next-session-progressed');
}, { device, colorScheme: scheme });
