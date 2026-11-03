import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { journey } from '../scripts/pw.mjs';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');
const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';
const ago = (n) => new Date(Date.now() - n * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });

await journey(`area-page-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  if (db('SELECT count(*) AS n FROM goal')[0].n === 0) {
    seed('goals.py', 'add', 'Body weight', '--area', 'Fitness', '--open-ended', '--unit', 'POUNDS', '--measure', 'level', '--start', '190.0', '--target', '175.0');
    seed('goals.py', 'add', 'Bench 225', '--area', 'Fitness', '--open-ended', '--unit', 'POUNDS', '--measure', 'level', '--start', '185.0', '--target', '225.0');
    seed('goals.py', 'add', 'Run 600 minutes', '--area', 'Fitness', '--open-ended', '--unit', 'MINUTES', '--measure', 'sum', '--start', '0', '--target', '600');
    const weight = [[40, 189.8], [37, 189.1], [34, 188.7], [31, 188.0], [28, 187.2], [25, 186.9], [22, 186.0], [19, 185.1], [16, 184.4], [3, 183.0], [2, 182.8], [2, 182.1]];
    for (const [d, v] of weight) seed('goals.py', '--date', ago(0), 'reading', '1', '--value', String(v), '--on', ago(d));
    for (const [d, v] of [[30, 190.0], [15, 200.0], [1, 210.0]]) seed('goals.py', 'reading', '2', '--value', String(v), '--on', ago(d));
    [30, 45, 20, 60, 35, 40, 50, 25, 45, 55, 30, 40, 60, 35, 50, 60, 20].forEach((v, i) => seed('goals.py', 'reading', '3', '--value', String(v), '--on', ago(20 - i)));
    seed('habits.py', 'add', 'Log weight', '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', ago(20));
    seed('habits.py', 'add', 'Gym', '--area', 'Fitness', '--per-week', '3', '--from', ago(20));
    seed('habits.py', 'add', 'Stretch 10 min', '--area', 'Fitness', '--weekdays', 'mon,tue,wed,thu,fri,sat,sun', '--from', ago(20));
    for (const n of [1, 2, 3, 4]) { seed('habits.py', 'done', '1', '--on', ago(n)); seed('habits.py', 'done', '3', '--on', ago(n)); }
    seed('habits.py', 'done', '2', '--on', ago(1));
    seed('allowances.py', 'add', 'Calories', '--area', 'Fitness', '--cap', '--period', 'day', '--unit', 'CALORIES', '--amount', '2200', '--from', ago(20));
    seed('allowances.py', 'add', 'Protein', '--area', 'Fitness', '--floor', '--period', 'day', '--unit', 'GRAMS', '--amount', '140', '--from', ago(20));
    seed('entries.py', 'log', '--amount', '550', '--unit', 'CALORIES', '--allowance', '1');
    seed('entries.py', 'log', '--amount', '80', '--unit', 'GRAMS', '--allowance', '2');
    // No CLI, route or form links an item to a Goal (grep: only core/ calls link_to_goal).
    // Precondition through core against the scratch DB only.
    execFileSync(path.join(repo, '.venv/bin/python'), ['-c', `
import sqlite3, sys
sys.path.insert(0, ${JSON.stringify(repo)})
from core.db import connect
from core.goal_progress import LinkedKind, link_to_goal
c = connect(${JSON.stringify(process.env.LV_VERIFY_DB)})
link_to_goal(c, 1, LinkedKind.HABIT, 1)
link_to_goal(c, 1, LinkedKind.ALLOWANCE, 1)
link_to_goal(c, 2, LinkedKind.HABIT, 2)
`]);
  }

  await page.goto('/areas');
  await page.getByRole('heading', { name: 'Areas', level: 1 }).waitFor();
  await page.locator('.area-item').first().waitFor();
  const hub = await page.locator('.area-item').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\n+/g, ' | ')));
  console.log('HUB', JSON.stringify(hub, null, 1));
  await step('hub');

  await page.getByRole('link', { name: 'Fitness Area' }).click();
  await page.getByTestId('area-page').waitFor();
  await page.locator('section.goal').first().waitFor();
  await step('fitness');
  console.log('SUMMARY', await page.locator('.area-summary').innerText());
  for (const g of await page.locator('section.goal').all()) {
    const name = (await g.locator('.goal__name').innerText()).replace(/\n/g, ' / ');
    const read = async () => ({
      headline: await g.getByTestId('goal-current').innerText(),
      delta: (await g.locator('.goal-now__delta').count()) ? await g.locator('.goal-now__delta').innerText() : null,
    });
    const fixed = {
      pill: await g.locator('.goal__pill').innerText(),
      ends: (await g.locator('.goal-ends').innerText()).replace(/\n/g, ' | '),
    };
    const byGrain = {};
    for (const k of ['D', 'W', 'M']) {
      await g.getByRole('group', { name: 'Chart grain' }).getByRole('button', { name: k, exact: true }).click();
      byGrain[k] = { ...(await read()), label: await g.locator('.measure-chart__label').innerText(), points: await g.locator('.measure-chart__dot').count() };
    }
    console.log('GOAL', name, JSON.stringify({ ...fixed, byGrain }));
    await g.getByRole('group', { name: 'Chart grain' }).getByRole('button', { name: 'D', exact: true }).click();
    console.log('  SERVES', JSON.stringify(await g.locator('.area-row').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\n+/g, ' | ')))));
  }
  console.log('LOOSE', JSON.stringify(await page.locator('section:not(.goal) .area-row').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\n+/g, ' | ')))));
  await step('fitness-after-grain-taps');
}, { device, colorScheme: scheme });
