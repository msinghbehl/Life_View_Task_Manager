import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { journey } from '../scripts/pw.mjs';
import { expect } from '../scripts/expect.mjs';

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../../..');
const device = process.env.LV_DEVICE ?? 'iPhone 13';
const scheme = process.env.LV_SCHEME ?? 'light';
const ago = (n) => new Date(Date.now() - n * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' });

await journey(`area-page-${device.replace(/\s/g, '')}-${scheme}`, async ({ page, step, db, seed }) => {
  const sfx = String(Date.now() % 100000);
  const N = { weight: `Body weight ${sfx}`, bench: `Bench 225 ${sfx}`, run: `Run 600 minutes ${sfx}`, log: `Log weight ${sfx}`, gym: `Gym ${sfx}`, cal: `Calories ${sfx}` };
  const id = (table, name) => db(`SELECT id FROM ${table} WHERE name = '${name}'`)[0].id;
  seed('goals.py', 'add', N.weight, '--area', 'Fitness', '--open-ended', '--unit', 'POUNDS', '--measure', 'level', '--start', '190.0', '--target', '175.0');
  seed('goals.py', 'add', N.bench, '--area', 'Fitness', '--open-ended', '--unit', 'POUNDS', '--measure', 'level', '--start', '185.0', '--target', '225.0');
  seed('goals.py', 'add', N.run, '--area', 'Fitness', '--open-ended', '--unit', 'MINUTES', '--measure', 'sum', '--start', '0', '--target', '600');
  const [wId, bId, rId] = [N.weight, N.bench, N.run].map((n) => id('goal', n));
  const weight = [[40, 189.8], [37, 189.1], [34, 188.7], [31, 188.0], [28, 187.2], [25, 186.9], [22, 186.0], [19, 185.1], [16, 184.4], [3, 183.0], [2, 182.8], [2, 182.1]];
  for (const [d, v] of weight) seed('goals.py', 'reading', String(wId), '--value', String(v), '--on', ago(d));
  for (const [d, v] of [[30, 190.0], [15, 200.0], [1, 210.0]]) seed('goals.py', 'reading', String(bId), '--value', String(v), '--on', ago(d));
  [30, 45, 20, 60, 35, 40, 50, 25, 45, 55, 30, 40, 60, 35, 50, 60, 20].forEach((v, i) => seed('goals.py', 'reading', String(rId), '--value', String(v), '--on', ago(20 - i)));
  for (const n of [N.log, N.gym]) seed('habits.py', 'add', n, '--area', 'Fitness', ...(n === N.gym ? ['--per-week', '3'] : ['--weekdays', 'mon,tue,wed,thu,fri,sat,sun']), '--from', ago(20));
  const [logId, gymId] = [N.log, N.gym].map((n) => id('habit', n));
  for (const d of [1, 2, 3, 4]) seed('habits.py', 'done', String(logId), '--on', ago(d));
  seed('habits.py', 'done', String(gymId), '--on', ago(1));
  seed('allowances.py', 'add', N.cal, '--area', 'Fitness', '--cap', '--period', 'day', '--unit', 'CALORIES', '--amount', '2200', '--from', ago(20));
  seed('entries.py', 'log', '--amount', '550', '--unit', 'CALORIES', '--allowance', String(id('allowance', N.cal)));
  // Linking is a precondition here; the link sheet itself is proven in streaks-shields-linking.mjs.
  const link = async (goal, kind, entity) => {
    const r = await page.request.post(`/goals/${goal}/links`, { data: { entity_kind: kind, entity_id: entity } });
    if (r.status() !== 201) throw new Error(`link ${kind} ${entity} -> goal ${goal}: ${r.status()}`);
  };
  await link(wId, 'habit', logId);
  await link(wId, 'allowance', id('allowance', N.cal));
  await link(bId, 'habit', gymId);

  await page.goto('/areas');
  await page.getByRole('heading', { name: 'Areas', level: 1 }).waitFor();
  await page.locator('.area-item').first().waitFor();
  await expect(page.locator('.area-item').first()).toContainText(/goals?/);
  const hub = await page.locator('.area-item').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\n+/g, ' | ')));
  console.log('HUB', JSON.stringify(hub, null, 1));
  await step('hub');

  await page.getByRole('link', { name: 'Fitness Area' }).click();
  await page.getByTestId('area-page').waitFor();
  await page.locator('section.goal').first().waitFor();
  await step('fitness');
  console.log('SUMMARY', await page.locator('.area-summary').innerText());
  for (const g of await page.locator('section.goal', { hasText: sfx }).all()) {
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
    const grains = await g.getByRole('group', { name: 'Chart grain' }).getByRole('button').allInnerTexts();
    for (const k of grains) {
      await g.getByRole('group', { name: 'Chart grain' }).getByRole('button', { name: k, exact: true }).click();
      byGrain[k] = { ...(await read()), label: await g.locator('.measure-chart__label').innerText(), points: await g.locator('.measure-chart__dot').count() };
    }
    console.log('GOAL', name, JSON.stringify({ ...fixed, byGrain }));
    await g.getByRole('group', { name: 'Chart grain' }).getByRole('button', { name: grains[0], exact: true }).click();
    console.log('  SERVES', JSON.stringify(await g.locator('.area-row').evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\n+/g, ' | ')))));
  }
  console.log('LOOSE', JSON.stringify(await page.locator('section:not(.goal) .area-row', { hasText: sfx }).evaluateAll((ns) => ns.map((n) => n.innerText.replace(/\n+/g, ' | ')))));
  const weightGoal = page.locator('section.goal', { hasText: N.weight });
  // LVTM-0041: the headline is the last completed Pacific Monday-Sunday week's mean, never the latest weigh-in.
  const dayOf = (iso) => Date.parse(`${iso}T00:00:00Z`);
  const weekStart = (iso) => new Date(dayOf(iso) - ((new Date(dayOf(iso)).getUTCDay() + 6) % 7) * 86_400_000).toISOString().slice(0, 10);
  const weeks = {};
  for (const [d, v] of weight) (weeks[weekStart(ago(d))] ??= []).push(Math.round(v * 10));
  const done = Object.keys(weeks).filter((w) => dayOf(w) + 6 * 86_400_000 < dayOf(ago(0))).sort();
  const wk = weeks[done.at(-1)];
  const expected = Math.floor(wk.reduce((a, b) => a + b, 0) / wk.length + 0.5) / 10;
  await expect(weightGoal.getByTestId('goal-current')).toHaveText(`${expected.toFixed(1)} lb`);
  await expect(weightGoal.locator('.goal-now__delta')).toContainText('since start');
  await expect(weightGoal.locator('.area-row', { hasText: N.log })).toHaveCount(1);
  await expect(page.locator('section:not(.goal) .area-row', { hasText: N.log })).toHaveCount(0);
  await expect(page.locator('section.goal', { hasText: N.run }).locator('.goal-ends')).toContainText('700 of 600 min');
  await step('fitness-after-grain-taps');

  await page.goto('/areas/abc');
  await expect(page.getByRole('heading', { name: 'No such Area', level: 1 })).toBeVisible();
}, { device, colorScheme: scheme });
