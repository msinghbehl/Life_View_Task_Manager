// Start a Session, log one set, and check that the rest timer sits in a sticky
// top bar that ends nothing, that Finish waits at the end of the list, and that
// finishing with sets unlogged takes two taps (ticket 148, the 1-of-18 Session
// the user ended by tapping Finish for the timer).
// Proves: the first tap leaves session.finished_at NULL, the second sets it,
// and the bar stays at the top of the viewport while the page scrolls.
//
//   node .claude/skills/verify-lifeview/journeys/train-finish-guard.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { blockOf, dialogOf, openSession, posted, requireNoSessions, seedGym, stepOnChip } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

await journey(`train-finish-guard-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  requireNoSessions(db);
  const finishedAt = () => db('SELECT finished_at FROM session ORDER BY id DESC LIMIT 1')[0].finished_at;
  const bar = page.locator('.training-bar');
  const finish = page.getByRole('button', { name: /^Finish/ });

  await openSession(page);
  const total = Number((await bar.innerText()).match(/of (\d+) sets/)[1]);
  await step('session-open');

  await stepOnChip(blockOf(page, 'Goblet Squat'), 1).click();
  await Promise.all([posted(page, '/sets', 'POST'), dialogOf(page).getByRole('button', { name: 'Log set' }).click()]);
  await expect(bar.getByRole('timer')).toHaveText(/^Rest \d:\d\d$/);
  await expect(bar).toContainText(`1 of ${total} sets`);
  await expect(bar.getByRole('button', { name: /finish/i })).toHaveCount(0);
  await step('timer-in-top-bar');

  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect(finish).toBeInViewport();
  const top = await bar.evaluate((el) => el.getBoundingClientRect().top);
  if (top !== 0) throw new Error(`the bar should stick to the top of the viewport, was at ${top}`);
  await step('scrolled-to-finish-bar-still-on-top');

  await finish.click();
  await expect(page.getByRole('button', { name: `Finish with ${total - 1} sets not logged? Tap again` })).toBeVisible();
  if (finishedAt() !== null) throw new Error(`the first tap finished the Session: ${finishedAt()}`);
  await step('first-tap-armed');

  await Promise.all([posted(page, '/finish', 'POST'), finish.click()]);
  await expect(page.getByText('Session logged')).toBeVisible();
  if (finishedAt() === null) throw new Error('the second tap did not finish the Session');
  await step('second-tap-finished');
}, { device, colorScheme: scheme });
