// Ticket 147c: switch a planned Goal on from its block -> Today leads with its Countdown,
// absorbs the Habit and the Allowance it serves, and ticking that Habit from inside the
// block moves the level from at risk to on pace.
//
//   node .claude/skills/verify-lifeview/journeys/today-countdown.mjs        # needs a fresh `up`
//   LV_DEVICE='iPhone SE' LV_SCHEME=dark node .claude/skills/verify-lifeview/journeys/today-countdown.mjs
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { pacific } from '../scripts/train.mjs';

const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';

const n = Date.now() % 100000;
const N = { goal: `Verify countdown ${n}`, habit: `Verify weigh ${n}`, cap: `Verify cap ${n}` };

const iso = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
const today = pacific(0);
const target = (() => {
  const d = new Date(`${today}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 70);
  return d.toISOString().slice(0, 10);
})();
// core.goal_checkpoints.month_ends: each month end from today's month, the last on the target.
const months = (() => {
  let count = 0;
  let [y, m] = today.split('-').map(Number);
  for (;;) {
    count += 1;
    if (iso(y, m, new Date(Date.UTC(y, m, 0)).getUTCDate()) >= target) return count;
    [y, m] = m === 12 ? [y + 1, 1] : [y, m + 1];
  }
})();

const ok = async (response, what) => {
  if (!response.ok()) throw new Error(`${what}: HTTP ${response.status()} ${await response.text()}`);
  return response.json();
};

await journey(`today-countdown-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  seed('goals.py', 'add', N.goal, '--area', 'Fitness', '--open-ended');
  seed('habits.py', 'add', N.habit, '--area', 'Fitness', '--per-week', '7', '--from', today);
  seed('allowances.py', 'add', N.cap, '--area', 'Fitness', '--cap', '--period', 'day', '--unit', 'CALORIES', '--amount', '2000', '--from', pacific(1));
  const [{ id: goalId }] = db(`SELECT id FROM goal WHERE name = '${N.goal}'`);
  const [{ id: habitId }] = db(`SELECT id FROM habit WHERE name = '${N.habit}'`);
  const [{ id: capId }] = db(`SELECT id FROM allowance WHERE name = '${N.cap}'`);

  // Flat months then the end weight: the weight line sits on today's reading, so the
  // week's zero slack is the only thing at risk, whatever today's date is: 7 a week,
  // anchored today, leaves no spare day until one is ticked. (A daily Habit's zero
  // slack is today's task, not a risk: 147c's orchestrator fix.)
  await ok(await page.request.post(`/goals/${goalId}/plan`, {
    data: { target_date: target, start_value: 2150, target_value: 2000, weight_targets: [...Array(months - 1).fill(2150), 2000] },
  }), 'plan');
  for (const [kind, id] of [['habit', habitId], ['allowance', capId]]) {
    await ok(await page.request.post(`/goals/${goalId}/links`, { data: { entity_kind: kind, entity_id: id } }), `link ${kind}`);
  }

  await page.goto('/');
  await expect(page.getByTestId('today-page')).toBeVisible();
  await expect(page.getByTestId('countdown')).toHaveCount(0);
  // A weekly Habit sits in the "This week" group, which opens collapsed.
  await page.getByRole('button', { name: /This week/ }).click();
  await expect(page.getByRole('button', { name: `Mark "${N.habit}" done` })).toBeVisible();
  await step('today-before-switch');

  await page.goto('/areas');
  await page.getByRole('link', { name: /Fitness/ }).first().click();
  const toggle = page.locator('section.goal', { hasText: N.goal }).getByRole('switch', { name: 'Count down every morning' });
  await expect(toggle).toHaveAttribute('aria-checked', 'false');
  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/entities/goal/${goalId}`) && r.request().method() === 'PATCH' && r.status() === 200),
    toggle.click(),
  ]);
  await expect(toggle).toHaveAttribute('aria-checked', 'true');
  const [{ countdown }] = db(`SELECT countdown FROM goal WHERE id = ${goalId}`);
  if (countdown !== 1) throw new Error(`goal.countdown is ${countdown}`);
  await step('switched-on');

  await page.goto('/');
  const block = page.getByTestId('countdown');
  await expect(block.getByRole('link', { name: N.goal })).toBeVisible();
  await expect(block.getByTestId('countdown-level')).toHaveText('at risk');
  const order = await page.locator('.page__scroll > .panel-stack > *').evaluateAll((els) =>
    els.map((el) => el.getAttribute('data-testid') ?? el.className),
  );
  if (order[0] !== 'countdown') throw new Error(`the block is not first: ${order}`);
  await expect(page.getByRole('button', { name: `Mark "${N.habit}" done` })).toHaveCount(1);
  await expect(block.getByRole('button', { name: `Mark "${N.habit}" done` })).toBeVisible();
  await expect(block).toContainText(N.cap);
  // Absorbed, not duplicated: the only day-group rows were these two, so it is gone.
  await expect(page.locator('.gauge-row', { hasText: N.cap })).toHaveCount(1);
  await expect(page.locator('section[aria-labelledby="period-day"]')).toHaveCount(0);
  await expect(block.getByTestId('countdown-yesterday')).toHaveText('Yesterday met');
  await step('countdown-at-risk');

  await Promise.all([
    page.waitForResponse((r) => r.url().endsWith(`/habits/${habitId}/completions`) && r.request().method() === 'POST' && r.status() === 201),
    block.getByRole('button', { name: `Mark "${N.habit}" done` }).click(),
  ]);
  await expect(block.getByTestId('countdown-level')).toHaveText('on pace');
  const done = db(`SELECT completed_on FROM habit_completion WHERE habit_id = ${habitId} AND voided_at IS NULL`);
  if (JSON.stringify(done) !== JSON.stringify([{ completed_on: today }])) throw new Error(`completions: ${JSON.stringify(done)}`);
  const served = await ok(await page.request.get('/countdown'), 'countdown');
  if (served.level !== 'on_pace' || served.goal.id !== goalId) throw new Error(`/countdown: ${JSON.stringify(served)}`);
  await step('countdown-on-pace');
}, { device, colorScheme: scheme });
