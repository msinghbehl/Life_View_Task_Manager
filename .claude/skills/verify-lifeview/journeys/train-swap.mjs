// Tickets 150 and 152: swap an exercise for good or just this session, on a finished
// Session and on an open one. Card A finished 3 days ago with one Goblet Squat set ->
// "Last session" -> both blocks offer Swap -> Swap Lying Leg Curls for Leg Extensions
// for good (a Correction) -> Swap Goblet Squat (lifted) for Dumbbell Squat for good (a
// Correction; the sheet lists the set, which then shows under Dumbbell Squat) -> Back ->
// Start session (Card A again) -> Swap Dumbbell Bench Press for Incline Dumbbell Press
// just this session, found by typing "inclined dumbbell press" (ticket 154) and taking
// the first result. A for-good swap changes the Slot (new exercise, load 0, increment
// NULL, re-seeded just before that Session) and that Session's prescribed set; a
// just-this-session swap changes the prescribed set alone. Nothing else changes, and
// no logged_set cell ever does.
//
//   node .claude/skills/verify-lifeview/journeys/train-swap.mjs
//   LV_SCHEME=dark LV_DEVICE='iPhone SE' node .claude/skills/verify-lifeview/journeys/train-swap.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, posted, requireNoSessions, seedFinishedRound, seedGym } from '../scripts/train.mjs';

const snapshot = (db) => ({
  slot: db('SELECT * FROM slot ORDER BY id'),
  prescribed: db('SELECT * FROM prescribed_set ORDER BY id'),
  logged: db('SELECT * FROM logged_set ORDER BY id'),
});

// Every changed cell, as "table#id.column".
function changes(before, after) {
  const out = [];
  for (const table of ['slot', 'prescribed', 'logged']) {
    if (before[table].length !== after[table].length) out.push(`${table}: row count changed`);
    after[table].forEach((row, i) => {
      for (const [k, v] of Object.entries(row)) if (before[table][i]?.[k] !== v) out.push(`${table}#${row.id}.${k}`);
    });
  }
  return out.sort();
}

// `query` is what gets typed; the pick is always the first result, so a wrong
// ranking picks the wrong exercise and the effect line below fails.
async function swap(page, step, from, to, { correction, query = to, forGood = true, sets = null }) {
  await blockOf(page, from).getByRole('button', { name: `Swap ${from} for another exercise` }).click();
  const d = dialogOf(page);
  await expect(d.getByText('Correction', { exact: true })).toHaveCount(correction ? 1 : 0);
  await d.getByLabel('Search exercises').fill(query);
  const first = d.getByRole('list', { name: 'Exercises' }).getByRole('button').first();
  await expect(first).toHaveAccessibleName(new RegExp(`^${to}`));
  await first.click();
  const scope = d.getByRole('radiogroup', { name: 'How long' });
  await expect(scope.getByRole('radio', { name: 'From now on' })).toHaveAttribute('aria-checked', 'true');
  if (!forGood) await scope.getByRole('radio', { name: 'Just this session' }).click();
  await expect(d.getByTestId('swap-effect')).toContainText(
    forGood
      ? `From now on Full Body A does ${to} instead of ${from}. This session's slot becomes ${to} too. Its weight starts over at what you lift.`
      : `This session's ${from} becomes ${to}. Full Body A still does ${from} next time.`,
  );
  if (sets) await expect(d.getByTestId('swap-sets')).toHaveText(sets);
  else await expect(d.getByTestId('swap-sets')).toHaveCount(0);
  await step(`confirm-${to.toLowerCase().replaceAll(' ', '-')}`);
  await Promise.all([posted(page, '/swap', 'POST'), d.getByRole('button', { name: `Swap to ${to}` }).click()]);
  await expect(d).toHaveCount(0);
  await expect(blockOf(page, to)).toBeVisible();
}

// Just this session: the prescribed set's exercise_id and load, and nothing else.
function expectSessionOnly(db, before, sessionId, to) {
  const [ex] = db(`SELECT id FROM exercise WHERE name = '${to}'`);
  const [ps] = db(`SELECT * FROM prescribed_set WHERE session_id = ${sessionId} AND exercise_id = ${ex.id}`);
  if (ps?.load !== 0) throw new Error(`prescribed_set: ${JSON.stringify(ps)}`);
  const changed = changes(before, snapshot(db));
  const want = [`prescribed#${ps.id}.exercise_id`, `prescribed#${ps.id}.load`].filter((c) => changed.includes(c));
  if (JSON.stringify(changed) !== JSON.stringify(want) || !changed.includes(`prescribed#${ps.id}.exercise_id`)) {
    throw new Error(`just this session changed more than its prescribed set: ${JSON.stringify(changed)}`);
  }
}

function expectOnly(db, before, sessionId, slotPosition, to) {
  const after = snapshot(db);
  const [slot] = db(`SELECT s.* FROM slot s JOIN exercise e ON e.id = s.exercise_id WHERE s.card_id = 1 AND s.position = ${slotPosition}`);
  const [ex] = db(`SELECT id FROM exercise WHERE name = '${to}'`);
  const [ps] = db(`SELECT * FROM prescribed_set WHERE session_id = ${sessionId} AND exercise_id = ${ex.id}`);
  const got = [slot.exercise_id, slot.load, slot.increment, slot.seeded_after_session_id, ps?.exercise_id, ps?.load];
  const want = [ex.id, 0, null, sessionId - 1, ex.id, 0];
  if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(`slot/prescribed_set: ${JSON.stringify({ got, want })}`);
  const changed = changes(before, after);
  const allowed = [`prescribed#${ps.id}.exercise_id`, `prescribed#${ps.id}.load`, ...['exercise_id', 'load', 'increment', 'seeded_after_session_id'].map((c) => `slot#${slot.id}.${c}`)];
  const stray = changed.filter((c) => !allowed.includes(c));
  if (stray.length || !changed.includes(`prescribed#${ps.id}.exercise_id`)) {
    throw new Error(`unexpected changes: ${JSON.stringify({ changed, allowed })}`);
  }
}

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-swap-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  const aId = seedFinishedRound(seed, db, { aDaysAgo: 3, sets: [['Goblet Squat', 9, 30, 1]] });

  await page.goto('/train?program_id=1');
  await page.getByRole('link', { name: /^Last session · / }).click();
  await expect(page).toHaveURL(new RegExp(`/train/sessions/${aId}$`));
  await expect(blockOf(page, 'Lying Leg Curls').getByRole('button', { name: /^Swap / })).toBeVisible();
  await expect(blockOf(page, 'Goblet Squat').getByRole('button', { name: /^Swap / })).toBeVisible();
  await step('finished-session-swap-offered-on-every-block');

  let before = snapshot(db);
  await swap(page, step, 'Lying Leg Curls', 'Leg Extensions', { correction: true });
  expectOnly(db, before, aId, 1, 'Leg Extensions');
  await expect(blockOf(page, 'Leg Extensions').getByRole('button', { name: 'Add set 1' })).toBeVisible();
  await step('finished-session-after-swap');

  before = snapshot(db);
  await swap(page, step, 'Goblet Squat', 'Dumbbell Squat', {
    correction: true,
    sets: 'Your 1 logged set (30.0 lb × 9) moves to Dumbbell Squat.',
  });
  expectOnly(db, before, aId, 0, 'Dumbbell Squat');
  await expect(blockOf(page, 'Dumbbell Squat').getByRole('button', { name: /^Edit set 1: 9 reps at 30\.0 lb/ })).toBeVisible();
  await step('finished-session-after-logged-swap');

  await page.getByRole('button', { name: 'Back' }).click();
  await Promise.all([posted(page, '/sessions', 'POST'), page.getByRole('button', { name: 'Start session' }).click()]);
  await expect(blockOf(page, 'Leg Extensions')).toBeVisible();
  const [{ id: openId }] = db('SELECT id FROM session WHERE finished_at IS NULL');
  await step('open-session');

  before = snapshot(db);
  await swap(page, step, 'Dumbbell Bench Press', 'Incline Dumbbell Press', {
    correction: false,
    query: 'inclined dumbbell press',
    forGood: false,
  });
  expectSessionOnly(db, before, openId, 'Incline Dumbbell Press');
  const [benchSlot] = db("SELECT e.name FROM slot_live s JOIN exercise e ON e.id = s.exercise_id WHERE s.card_id = 1 AND s.position = 2");
  if (benchSlot?.name !== 'Dumbbell Bench Press') throw new Error(`Card A slot 2: ${JSON.stringify(benchSlot)}`);
  await step('open-session-after-just-this-session-swap');
}, { device, colorScheme: scheme });
