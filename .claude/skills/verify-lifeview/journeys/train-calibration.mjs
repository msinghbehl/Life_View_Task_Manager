// Card A first lifted 3 days ago: Goblet Squat 12 x 120 and 8 x 35 (one set in range),
// Lying Leg Curls 12 x 120 and 12 x 140 (all above the range), Arnold Dumbbell Press
// 6 x 30 and 5 x 25 (all below it). Preview -> Start session.
// Proves ticket 139 D2: inside the two-week window a verdict settles a weight and never
// jumps one. In range opens at the heaviest in-range load, above range at the heaviest
// lifted, below range at the lightest. The target lines say "calibrating until" the day
// the window ends, and the frozen prescribed_set.load is the settled weight.
//
//   node .claude/skills/verify-lifeview/journeys/train-calibration.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, openSession, pacific, seedFinishedRound, seedGym } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const monthDay = (iso, plusDays) => {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + plusDays);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
};

await journey(`train-calibration-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  seedFinishedRound(seed, db, {
    aDaysAgo: 3,
    sets: [
      ['Goblet Squat', 12, 120], ['Goblet Squat', 8, 35],
      ['Lying Leg Curls', 12, 120], ['Lying Leg Curls', 12, 140],
      ['Arnold Dumbbell Press', 6, 30], ['Arnold Dumbbell Press', 5, 25],
    ],
  });
  const settled = [['Goblet Squat', '35.0', 350], ['Lying Leg Curls', '140.0', 1400], ['Arnold Dumbbell Press', '25.0', 250]];
  const windowEnds = monthDay(pacific(3), 14);
  const untouchedEnds = monthDay(pacific(0), 14);

  await page.goto('/train?program_id=1');
  await expect(page.getByRole('button', { name: 'Start session' })).toBeVisible();
  for (const [name, lb] of settled) {
    await expect(page.locator('li', { hasText: name })).toContainText(`3 × 8-10 @ ${lb} lb`);
  }
  await step('preview-opens-at-the-settled-weights');

  await openSession(page);
  for (const [name, lb] of settled) {
    await expect(blockOf(page, name).locator('.training-exercise__target')).toHaveText(
      `3 × 8-10 @ ${lb} lb · calibrating until ${windowEnds}`,
    );
  }
  await expect(blockOf(page, 'Dumbbell Bench Press').locator('.training-exercise__target')).toHaveText(
    `3 × 8-10 · calibrating until ${untouchedEnds}`,
  );
  await step('target-lines-say-calibrating-until');

  const rows = db(`SELECT e.name, p.load FROM prescribed_set p JOIN exercise e ON e.id = p.exercise_id
    WHERE p.session_id = (SELECT max(id) FROM session) AND e.name IN ('Goblet Squat', 'Lying Leg Curls', 'Arnold Dumbbell Press')`);
  const byName = Object.fromEntries(rows.map((r) => [r.name, r.load]));
  for (const [name, , load] of settled) {
    if (byName[name] !== load) throw new Error(`${name} froze at ${byName[name]}, want ${load}: ${JSON.stringify(rows)}`);
  }
}, { device, colorScheme: scheme });
