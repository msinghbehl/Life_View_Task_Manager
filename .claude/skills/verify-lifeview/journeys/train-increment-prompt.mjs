// Goblet Squat first lifted 20 days ago (past its two-week calibration window, which
// never asks for a jump) -> today's Session -> log all three sets at the top of the
// rep range -> the "smallest jump" prompt appears -> type 5 and Save.
// Proves tickets 137/138: the text input is not squeezed to a sliver by its Save
// button (it measured 22px twice), and Save writes slot.increment = 50 (5 lb, scaled).
// The probe in pw.mjs fails any step whose visible control lays out under 24px, so a
// regression names the control even if this width check were removed.
//
//   node .claude/skills/verify-lifeview/journeys/train-increment-prompt.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, openSession, posted, seedFinishedRound, seedGym, stepOnChip } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-increment-prompt-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  seedFinishedRound(seed, db, { aDaysAgo: 20, sets: [['Goblet Squat', 10, 20], ['Goblet Squat', 10, 20], ['Goblet Squat', 10, 20]] });
  await openSession(page);
  const squat = blockOf(page, 'Goblet Squat');
  const d = dialogOf(page);

  for (const n of [1, 2, 3]) {
    await stepOnChip(squat, n).click();
    await Promise.all([posted(page, '/sets', 'POST'), d.getByRole('button', { name: 'Log set' }).click()]);
    await expect(d).toHaveCount(0);
  }
  const input = squat.getByRole('textbox', { name: 'Smallest increment for Goblet Squat, in pounds' });
  await expect(input).toBeVisible();
  await step('prompt-visible');
  const width = (await input.boundingBox()).width;
  if (width < 120) throw new Error(`the increment input is ${width}px wide, want at least 120`);

  await input.fill('5');
  await Promise.all([posted(page, '/slots/', 'PATCH'), squat.getByRole('button', { name: 'Save' }).click()]);
  await expect(input).toHaveCount(0);
  await step('increment-saved');
  const rows = db(
    "SELECT s.increment FROM slot s JOIN exercise e ON e.id = s.exercise_id WHERE e.name = 'Goblet Squat'",
  );
  if (rows.length !== 1 || rows[0].increment !== 50) throw new Error(`slot.increment: ${JSON.stringify(rows)}`);
  console.log(`increment input measured ${width}px`);
}, { device, colorScheme: scheme });
