// Ticket 150: swap an exercise for good, on a finished Session and on an open one.
// Card A finished 3 days ago with one Goblet Squat set -> "Last session" -> Goblet Squat
// (lifted) offers no Swap -> Swap Lying Leg Curls for Leg Extensions (a Correction) ->
// Back -> Start session (Card A again) -> Swap Dumbbell Bench Press for Incline Dumbbell
// Press, found by typing "inclined dumbbell press" (ticket 154) and taking the first
// result. After each swap the DB shows the Slot (new exercise, load 0, increment NULL,
// re-seeded just before that Session), that Session's prescribed set, and nothing else.
//
//   node .claude/skills/verify-lifeview/journeys/train-swap.mjs
//   LV_SCHEME=dark LV_DEVICE='iPhone SE' node .claude/skills/verify-lifeview/journeys/train-swap.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, posted, requireNoSessions, seedFinishedRound, seedGym } from '../scripts/train.mjs';

const snapshot = (db) => ({
  slot: db('SELECT * FROM slot ORDER BY id'),
  prescribed: db('SELECT * FROM prescribed_set ORDER BY id'),
  logged: db('SELECT id, voided_at FROM logged_set ORDER BY id'),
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
async function swap(page, step, from, to, { correction, query = to }) {
  await blockOf(page, from).getByRole('button', { name: `Swap ${from} for another exercise` }).click();
  const d = dialogOf(page);
  await expect(d.getByText('Correction', { exact: true })).toHaveCount(correction ? 1 : 0);
  await d.getByLabel('Search exercises').fill(query);
  const first = d.getByRole('list', { name: 'Exercises' }).getByRole('button').first();
  await expect(first).toHaveAccessibleName(new RegExp(`^${to}`));
  await first.click();
  await expect(d.getByTestId('swap-effect')).toContainText(
    `From now on Full Body A does ${to} instead of ${from}. This session's slot becomes ${to} too. Its weight starts over at what you lift.`,
  );
  await step(`confirm-${to.toLowerCase().replaceAll(' ', '-')}`);
  await Promise.all([posted(page, '/swap', 'POST'), d.getByRole('button', { name: `Swap to ${to}` }).click()]);
  await expect(d).toHaveCount(0);
  await expect(blockOf(page, to)).toBeVisible();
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
  await expect(blockOf(page, 'Goblet Squat').getByRole('button', { name: /^Swap / })).toHaveCount(0);
  await step('finished-session-swap-offered-on-unlogged-only');

  let before = snapshot(db);
  await swap(page, step, 'Lying Leg Curls', 'Leg Extensions', { correction: true });
  expectOnly(db, before, aId, 1, 'Leg Extensions');
  await expect(blockOf(page, 'Leg Extensions').getByRole('button', { name: 'Add set 1' })).toBeVisible();
  await step('finished-session-after-swap');

  await page.getByRole('button', { name: 'Back' }).click();
  await Promise.all([posted(page, '/sessions', 'POST'), page.getByRole('button', { name: 'Start session' }).click()]);
  await expect(blockOf(page, 'Leg Extensions')).toBeVisible();
  const [{ id: openId }] = db('SELECT id FROM session WHERE finished_at IS NULL');
  await step('open-session');

  before = snapshot(db);
  await swap(page, step, 'Dumbbell Bench Press', 'Incline Dumbbell Press', { correction: false, query: 'inclined dumbbell press' });
  expectOnly(db, before, openId, 2, 'Incline Dumbbell Press');
  await step('open-session-after-swap');
}, { device, colorScheme: scheme });
