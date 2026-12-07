// Ticket 147b: plan an Open-ended Goal into months from its block -> the Goal is Dated and
// Measured in place, its first Reading is today's weight, and it owns a weight and a strength
// Checkpoint per month end. Then a weigh-in and a gym Session land, and the current month moves.
//
//   node .claude/skills/verify-lifeview/journeys/goal-plan.mjs        # needs a fresh `up`
//   LV_DEVICE='iPhone SE' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/goal-plan.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { pacific, seedFinishedRound, seedGym } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const n = Date.now() % 100000;
const goalName = `Verify plan ${n}`;

const iso = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
const today = pacific(0);
const target = (() => {
  const d = new Date(`${today}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 70);
  return d.toISOString().slice(0, 10);
})();
// core.goal_checkpoints.month_ends: each month end from today's month, the last on the target.
const monthEnds = (() => {
  const ends = [];
  let [y, m] = today.split('-').map(Number);
  for (;;) {
    const end = iso(y, m, new Date(Date.UTC(y, m, 0)).getUTCDate());
    if (end >= target) return [...ends, target];
    ends.push(end);
    [y, m] = m === 12 ? [y + 1, 1] : [y, m + 1];
  }
})();

await journey(`goal-plan-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seedGym(seed, db);
  seed('goals.py', 'add', goalName, '--area', 'Fitness', '--open-ended');
  const [{ id: goalId }] = db(`SELECT id FROM goal WHERE name = '${goalName}'`);

  await page.goto('/areas');
  await page.getByRole('link', { name: /Fitness/ }).first().click();
  const goal = page.locator('section.goal', { hasText: goalName });
  await expect(goal).toBeVisible();
  await step('before-plan');

  await goal.getByRole('button', { name: 'Plan it' }).click();
  const sheet = page.getByRole('dialog');
  await sheet.getByLabel('Target date').fill(target);
  await sheet.getByLabel("Today's weight (lb)").fill('215.0');
  await sheet.getByLabel('End weight (lb)').fill('200.0');
  await expect(sheet.locator('.plan-month')).toHaveCount(monthEnds.length);
  await expect(sheet.getByRole('button', { name: 'Save plan' })).toBeDisabled();
  await sheet.getByLabel('I understand the date and measure are permanent').check();
  await step('sheet-filled');
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/goals/${goalId}/plan`) && r.request().method() === 'POST' && r.status() === 201),
    sheet.getByRole('button', { name: 'Save plan' }).click(),
  ]);
  await expect(page.getByRole('dialog')).toHaveCount(0);

  const now = goal.locator('.cp-now');
  await expect(now.getByTestId('cp-weight')).toContainText('215.0 lb →');
  await expect(now.getByTestId('cp-strength')).toContainText('No lifts logged yet');
  await step('after-plan');

  const [row] = db(`SELECT kind, target_date, unit, measure_kind, start_value, target_value, review_cadence_days FROM goal WHERE id = ${goalId}`);
  const want = { kind: 'dated', target_date: target, unit: 'POUNDS', measure_kind: 'level', start_value: 2150, target_value: 2000, review_cadence_days: null };
  if (JSON.stringify(row) !== JSON.stringify(want)) throw new Error(`goal row: ${JSON.stringify(row)}`);
  const readings = db(`SELECT amount, occurred_on, source FROM goal_reading_live WHERE goal_id = ${goalId}`);
  if (JSON.stringify(readings) !== JSON.stringify([{ amount: 2150, occurred_on: today, source: 'web' }])) {
    throw new Error(`first Reading: ${JSON.stringify(readings)}`);
  }
  const checkpoints = db(`SELECT kind, due_on, target_value FROM goal_checkpoint_live WHERE goal_id = ${goalId} ORDER BY due_on, kind`);
  const dues = [...new Set(checkpoints.map((c) => c.due_on))];
  if (checkpoints.length !== 2 * monthEnds.length || JSON.stringify(dues) !== JSON.stringify(monthEnds)) {
    throw new Error(`checkpoints: ${JSON.stringify(checkpoints)} for month ends ${monthEnds}`);
  }
  const last = checkpoints.filter((c) => c.kind === 'weight').at(-1);
  if (last.target_value !== 2000 || checkpoints.some((c) => (c.kind === 'strength') !== (c.target_value === null))) {
    throw new Error(`checkpoint targets: ${JSON.stringify(checkpoints)}`);
  }

  // Both of today's weigh-ins (215.0, 212.0) are this week so far: the headline is their mean (LVTM-0041).
  seed('goals.py', 'reading', String(goalId), '--value', '212.0');
  seedFinishedRound(seed, db, { aDaysAgo: 3, sets: [['Goblet Squat', 12, 120]] });
  await page.reload();
  await expect(now.getByTestId('cp-weight')).toContainText('213.5 lb →');
  await expect(now.getByTestId('cp-strength')).toContainText('1/1');
  await expect(now.getByRole('list', { name: 'Gains due soonest' })).toContainText('Goblet Squat');
  await step('after-weigh-in-and-session');

  // 158 D5: the start / done-of / target line wraps inside its panel instead of overflowing it.
  const ends = await goal.locator('.goal-ends').evaluate((el) => {
    const panel = el.closest('section.goal').getBoundingClientRect();
    const spans = [...el.children].map((c) => c.getBoundingClientRect());
    return {
      scrollWidth: el.scrollWidth, clientWidth: el.clientWidth, panelRight: panel.right, panelLeft: panel.left,
      spans: spans.map((r) => ({ left: r.left, right: r.right })),
    };
  });
  if (ends.scrollWidth > ends.clientWidth || ends.spans.some((s) => s.right > ends.panelRight + 0.5 || s.left < ends.panelLeft - 0.5)) {
    throw new Error(`.goal-ends overflows its panel: ${JSON.stringify(ends)}`);
  }
}, { device, colorScheme: scheme });
