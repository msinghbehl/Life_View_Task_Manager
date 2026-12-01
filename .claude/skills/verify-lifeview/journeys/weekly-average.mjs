// Ticket 162 (LVTM-0041): a level Goal reads its weekly average. Two weeks of daily weigh-ins whose
// mean differs from the latest one: the Area page headline is LAST completed week's mean with its
// week named, "this week so far" sits beneath it, the chart draws daily dots faintly under a weekly
// line, a newer weigh-in moves only the week so far, and voiding a Reading moves the average.
//
// There is no HTTP route that logs a Reading (only the bot does), so Readings are seeded through
// `scripts/goals.py` (core's own add_reading), and the Reading *receipt* is proven in
// tests/test_162_weekly_average.py instead.
//
//   node .claude/skills/verify-lifeview/journeys/weekly-average.mjs        # needs a fresh `up`
//   LV_DEVICE='iPhone SE' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/weekly-average.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { pacific } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const todayIso = pacific(0);
const mondayOffset = (new Date(`${todayIso}T00:00:00Z`).getUTCDay() + 6) % 7; // days since Monday
const ago = (n) => pacific(n);
const monday = (n) => ago(mondayOffset - n); // Monday + n days
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const short = (iso) => `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${Number(iso.slice(8, 10))}`;
const tenths = (n) => (n / 10).toFixed(1);
const mean = (xs) => Math.floor(xs.reduce((a, b) => a + b, 0) / xs.length + 0.5);

const goalName = `Verify weekly ${Date.now() % 100000}`;

await journey(`weekly-average-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('goals.py', 'add', goalName, '--area', 'Fitness', '--open-ended', '--unit', 'POUNDS',
    '--measure', 'level', '--start', '220.0', '--target', '200.0');
  const [{ id: goalId }] = db(`SELECT id FROM goal WHERE name = '${goalName}'`);
  const log = (daysAgo, value) => seed('goals.py', 'reading', String(goalId), '--value', value, '--on', daysAgo);

  const prior = [[monday(-14), '218.0'], [monday(-12), '216.0']];
  const last = [[monday(-7), '214.0'], [monday(-5), '212.0'], [monday(-3), '210.0']];
  const thisWeek = [[monday(0), '208.0'], ...(mondayOffset >= 1 ? [[monday(1), '206.0']] : [])];
  for (const [on, v] of [...prior, ...last, ...thisWeek]) log(on, v);
  const lastMean = mean([2140, 2120, 2100]);
  const soFar = thisWeek.map(([, v]) => Number(v) * 10);

  await page.goto('/areas');
  await page.getByRole('link', { name: 'Fitness Area' }).click();
  await page.getByTestId('area-page').waitFor();
  const goal = page.locator('section.goal', { hasText: goalName });
  await expect(goal).toBeVisible();
  await expect(goal.getByTestId('goal-current')).toHaveText(`${tenths(lastMean)} lb`);
  await expect(goal.getByTestId('goal-current-label')).toContainText(`week of ${short(monday(-7))} avg`);
  await expect(goal.getByTestId('goal-week-so-far')).toContainText(
    `this week so far ${tenths(mean(soFar))} · ${soFar.length} ${soFar.length === 1 ? 'weigh-in' : 'weigh-ins'}`);
  await expect(goal.locator('.measure-chart__dot[data-faint="true"]')).toHaveCount(prior.length + last.length + thisWeek.length);
  await expect(goal.locator('.measure-chart__dot[data-avg="true"]')).toHaveCount(3);
  await step('area-weekly-headline');

  // A newer weigh-in today moves the week so far, never the headline.
  log(ago(0), '200.0');
  await page.reload();
  const withToday = [...soFar, 2000];
  await expect(goal.getByTestId('goal-current')).toHaveText(`${tenths(lastMean)} lb`);
  await expect(goal.getByTestId('goal-week-so-far')).toContainText(`this week so far ${tenths(mean(withToday))}`);
  await step('area-after-newer-weigh-in');

  // Voiding one of last week's Readings moves the average.
  const [{ id: readingId }] = db(`SELECT id FROM goal_reading WHERE goal_id = ${goalId} AND amount = 2140`);
  seed('goals.py', 'void-reading', String(readingId));
  await page.reload();
  await expect(goal.getByTestId('goal-current')).toHaveText(`${tenths(mean([2120, 2100]))} lb`);
  await step('area-after-void');

  const [{ n }] = db(`SELECT count(*) AS n FROM goal_reading WHERE goal_id = ${goalId} AND voided_at IS NULL`);
  if (n !== prior.length + last.length + thisWeek.length) throw new Error(`live readings: ${n}`);
}, { device, colorScheme: scheme });
