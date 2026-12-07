// Streak ring/chip, Shield, Freeze behind the row menu, linking a Habit or
// Allowance to a Goal from the web, and the Area-scoped heatmap.
//
//   LV_DEVICE='Desktop Chrome' LV_SCHEME=light node .claude/skills/verify-lifeview/journeys/streaks-shields-linking.mjs
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';
import { frozenRanges } from '../scripts/month.mjs';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');
const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';
const pacific = (n) => new Date(Date.now() - n * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });

const NINE = 'Nine day streak';
const FROZEN = 'Frozen four';
const CAP = 'Verify cap';
const FIT_GOAL = 'Verify fitness goal';
const FIN_GOAL = 'Verify finance goal';

await journey(`streaks-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  if (db(`SELECT count(*) AS n FROM habit WHERE name = '${NINE}'`)[0].n === 0) {
    seed('habits.py', 'add', NINE, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', pacific(30));
    const nineId = db(`SELECT id FROM habit WHERE name = '${NINE}'`)[0].id;
    for (let n = 1; n <= 9; n += 1) seed('habits.py', 'done', String(nineId), '--on', pacific(n));
    seed('habits.py', 'add', FROZEN, '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', pacific(30));
    seed('habits.py', 'add', 'Weekly gym', '--area', 'Fitness', '--per-week', '3', '--from', pacific(30));
    seed('habits.py', 'add', 'Finance miss', '--area', 'Financial', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', pacific(12));
    seed('allowances.py', 'add', CAP, '--area', 'Fitness', '--cap', '--period', 'day', '--unit', 'CALORIES', '--amount', '2000', '--from', pacific(30));
    seed('goals.py', 'add', FIT_GOAL, '--area', 'Fitness', '--open-ended');
    seed('goals.py', 'add', FIN_GOAL, '--area', 'Financial', '--open-ended');
    // No terminal tool freezes a past day: four frozen days this month,
    // none today, go in through core on the scratch DB. `frozenRanges` keeps
    // all four inside the month, so the last days of a month cannot fail it.
    const frozenId = db(`SELECT id FROM habit WHERE name = '${FROZEN}'`)[0].id;
    execFileSync(path.join(repo, '.venv/bin/python'), ['-c', `
import sys
from datetime import date
sys.path.insert(0, ${JSON.stringify(repo)})
from core.db import connect
from core.habit_log import add_pause
from core.sources import Source
c = connect(${JSON.stringify(process.env.LV_VERIFY_DB)})
today = date.fromisoformat(${JSON.stringify(pacific(0))})
for a, b in ${JSON.stringify(frozenRanges(pacific(0)))}:
    add_pause(c, ${frozenId}, date.fromisoformat(a), date.fromisoformat(b), today, None, source=Source.SCRIPT)
`]);
  }
  const habitId = (n) => db(`SELECT id FROM habit WHERE name = '${n}'`)[0].id;
  const row = (name) => page.locator('.rows > li', { hasText: name });
  const streakPanel = async (kind) =>
    (await (await page.request.get(`/widgets/streak-panel?all_areas=true&entity_kind=${kind}&window=today`)).json()).items;

  await page.goto('/');
  await expect(row(NINE)).toBeVisible();
  const before = (await streakPanel('habit')).find((h) => h.name === NINE);
  await step('today-ring-and-chip');

  const ring = row(NINE).locator('.streak-ring');
  await expect(ring).toHaveAttribute('aria-label', /9-day streak/);
  await ring.click();
  await expect(page.getByRole('dialog')).toContainText('1 more days earns a Shield at 10');
  await step('detail-sheet');
  await page.getByRole('button', { name: 'Close' }).click();

  await expect(row(CAP).locator('.streak-chip')).toBeVisible();
  await expect(row(FROZEN).locator('.row-frozen-count')).toHaveText('❄4');
  await step('loud-count');

  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && r.url().includes(`/habits/${habitId(NINE)}/completions`) && r.ok()),
    row(NINE).getByRole('button', { name: `Mark "${NINE}" done` }).click(),
  ]);
  await expect(row(NINE).locator('.streak-ring')).toHaveText('10');
  const after = (await streakPanel('habit')).find((h) => h.name === NINE);
  if (after.shields_held !== 0) throw new Error('a Shield exists only once its period closes; ticking the 10th must not earn one');
  await expect(row(NINE).getByTestId('shield-badges')).toHaveCount(0);
  await step('after-tick-to-10');
  console.log(`observed: before ${JSON.stringify({ s: before.current_streak, sh: before.shields_held })} after ${JSON.stringify({ s: after.current_streak, sh: after.shields_held, next: after.next_shield_at })}`);

  await row(NINE).getByRole('button', { name: `More for ${NINE}` }).click();
  await expect(page.getByRole('dialog').getByRole('button', { name: /^Freeze "/ })).toContainText('0 this month');
  await step('menu');
  await page.getByRole('dialog').getByRole('button', { name: /^Freeze "/ }).click();
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && r.url().includes(`/habits/${habitId(NINE)}/pause`) && r.ok()),
    page.getByRole('button', { name: 'confirm' }).click(),
  ]);
  await expect(row(NINE)).toContainText('Resting today');
  await step('resting');
  const paused = db(`SELECT id, paused_from, voided_at FROM habit_pause WHERE habit_id = ${habitId(NINE)}`);
  if (paused.length !== 1 || paused[0].voided_at !== null) throw new Error(`freeze row: ${JSON.stringify(paused)}`);

  await row(NINE).getByRole('button', { name: `More for ${NINE}` }).click();
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'DELETE' && r.url().includes('/pause/')),
    page.getByRole('dialog').getByRole('button', { name: /^Un-freeze / }).click(),
  ]);
  await expect(row(NINE)).not.toContainText('Resting today');
  const voided = db(`SELECT voided_at FROM habit_pause WHERE habit_id = ${habitId(NINE)}`);
  if (voided.length !== 1 || voided[0].voided_at === null) throw new Error(`unfreeze should void: ${JSON.stringify(voided)}`);

  // Link a Habit to a Goal from the Goal block.
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Areas' }).click();
  await page.getByRole('link', { name: /Fitness/ }).first().click();
  const goalBlock = page.locator('section.goal', { hasText: FIT_GOAL });
  await goalBlock.getByRole('button', { name: '+ Link a habit or allowance' }).click();
  await step('link-sheet-goal');
  await page.getByRole('dialog').getByRole('checkbox', { name: new RegExp(NINE) }).check();
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && /\/goals\/\d+\/links$/.test(r.url()) && r.status() === 201),
    page.getByRole('button', { name: 'Save links' }).click(),
  ]);
  await expect(goalBlock.locator('[data-row-name]', { hasText: NINE })).toHaveCount(1);
  await expect(page.locator('section:not(.goal) [data-row-name]', { hasText: NINE })).toHaveCount(0);
  await step('habit-in-goal');
  const l1 = db(`SELECT goal_id, entity_kind, entity_id, deleted_at FROM goal_link WHERE entity_kind='habit' AND entity_id=${habitId(NINE)}`);
  if (l1.length !== 1 || l1[0].deleted_at !== null) throw new Error(`link row: ${JSON.stringify(l1)}`);

  // Area heatmap is scoped: differs from the all-Areas one.
  const hm = async (q) =>
    (await (await page.request.get(`/widgets/heatmap?since=${pacific(10)}&until=${pacific(1)}&${q}`)).json()).items.map((d) => d.state).join(',');
  // ⚠️ Compared against Financial, not Fitness. Fitness reads `partial` on
  // every day of this window whenever `frozenRanges` puts the whole pause in
  // the future (the 1st and 2nd of a month), so Fitness == all-Areas then and
  // this failed one day in fifteen. Financial is one never-done Habit, so it
  // is `none met` where all-Areas is `partial` (the nine-day streak), any day.
  const finId = db(`SELECT id FROM area WHERE label = 'Financial'`)[0].id;
  const all = await hm('all_areas=true');
  const fin = await hm(`area_id=${finId}`);
  console.log(`heatmap all=${all}\nheatmap fin=${fin}`);
  if (all === fin) throw new Error('Area-scoped heatmap equals the all-Areas one');
  await expect(page.getByText('Everything in Fitness')).toBeVisible();

  // Unlink: soft delete.
  await goalBlock.getByRole('button', { name: '+ Link a habit or allowance' }).click();
  await page.getByRole('dialog').getByRole('checkbox', { name: new RegExp(NINE) }).uncheck();
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'DELETE' && r.url().includes('/links/habit/')),
    page.getByRole('button', { name: 'Save links' }).click(),
  ]);
  const l2 = db(`SELECT id, deleted_at FROM goal_link WHERE entity_kind='habit' AND entity_id=${habitId(NINE)}`);
  if (l2.length !== 1 || l2[0].deleted_at === null) throw new Error(`unlink should soft-delete: ${JSON.stringify(l2)}`);
  await step('unlinked');

  // Link an Allowance from a Today row's menu, across Areas.
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Today' }).click();
  await row(CAP).getByRole('button', { name: `More for ${CAP}` }).click();
  await page.getByRole('button', { name: /Link to a goal/ }).click();
  await step('link-sheet-entity');
  await page.getByRole('dialog').getByRole('checkbox', { name: new RegExp(FIN_GOAL) }).check();
  await Promise.all([
    page.waitForResponse((r) => r.request().method() === 'POST' && /\/goals\/\d+\/links$/.test(r.url()) && r.status() === 201),
    page.getByRole('button', { name: 'Save links' }).click(),
  ]);
  const l3 = db(`SELECT g.name AS goal, l.entity_kind, l.deleted_at FROM goal_link l JOIN goal g ON g.id = l.goal_id WHERE l.entity_kind='allowance'`);
  if (l3.length !== 1 || l3[0].goal !== FIN_GOAL || l3[0].deleted_at !== null) throw new Error(`allowance link: ${JSON.stringify(l3)}`);
  await page.getByRole('navigation', { name: 'Primary' }).getByRole('link', { name: 'Areas' }).click();
  await page.getByRole('link', { name: /Financial/ }).first().click();
  await expect(page.locator('section.goal', { hasText: FIN_GOAL }).locator('[data-row-name]', { hasText: CAP })).toHaveCount(1);
  await step('allowance-in-finance-goal');
}, { device, colorScheme: scheme });
