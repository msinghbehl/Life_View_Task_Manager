import { expect, test, type Page } from '@playwright/test';
import { mockFitness } from './areaFixtures';
import { buildSeries } from '../../src/lib/measureSeries';

test.beforeEach(async ({ page }) => {
  await mockFitness(page);
});

const block = (page: Page, name: string) => page.locator('section.goal', { hasText: name });
const grain = (b: ReturnType<typeof block>, g: 'D' | 'W' | 'M') =>
  b.getByRole('group', { name: 'Chart grain' }).getByRole('button', { name: g, exact: true });

test.describe('measured Goal numbers come from the server, not from the chart', () => {
  test('B1: the headline is current_value and no grain moves it', async ({ page }) => {
    await page.goto('/areas/1');
    const b = block(page, 'Body weight');
    for (const g of ['W', 'M'] as const) {
      await grain(b, g).click();
      await expect(b.getByTestId('goal-current')).toHaveText('184.0 lb');
    }
    // Bench at M used to read 203.6 (a bucket mean); the truth is last week's 200.0.
    const bench = block(page, 'Bench 225');
    await grain(bench, 'M').click();
    await expect(bench.getByTestId('goal-current')).toHaveText('200.0 lb');
  });

  test('B2: a sum Goal shows its running total, never a per-bucket average', async ({ page }) => {
    await page.goto('/areas/1');
    const b = block(page, 'Run 600 minutes');
    await expect(b.getByTestId('goal-current')).toHaveText('700 min');
    for (const g of ['D', 'W', 'M'] as const) {
      await grain(b, g).click();
      await expect(b.getByTestId('goal-current')).toHaveText('700 min');
      // The last plotted point is the total as of the last Reading.
      await expect(b.locator('.measure-chart__dot').last()).toHaveAttribute('title', /700 min$/);
    }
    await expect(b.locator('.measure-chart__label')).toContainText('Running total');
  });

  test('B3: the change is measured from the start value and coloured by direction', async ({ page }) => {
    await page.goto('/areas/1');
    const down = block(page, 'Body weight').locator('.goal-now__delta');
    await expect(down).toHaveText('−6.0 lb since start');
    await expect(down).toHaveAttribute('data-good', 'true');
    const up = block(page, 'Bench 225').locator('.goal-now__delta');
    await expect(up).toHaveText('+15.0 lb since start');
    await expect(up).toHaveAttribute('data-good', 'true');
  });

  test('B4: progress and target are shown, overshoot is shown uncapped as reached', async ({ page }) => {
    await page.goto('/areas/1');
    const w = block(page, 'Body weight');
    await expect(w.locator('.goal__pill')).toHaveText('40%');
    await expect(w.locator('.goal-ends')).toHaveText('190.0 lb start6.0 of 15.0 lb175.0 lb target');
    const bench = block(page, 'Bench 225');
    await expect(bench.locator('.goal__pill')).toHaveText('38%');
    await expect(bench.locator('.goal-ends')).toContainText('15.0 of 40.0 lb');
    const run = block(page, 'Run 600 minutes');
    await expect(run.locator('.goal__pill')).toHaveText('✓ 117%');
    await expect(run.locator('.goal-bar')).toHaveAttribute('data-reached', 'true');
    await expect(run.locator('.goal-ends')).toContainText('700 of 600 min');
  });

  test('a Goal with no measure shows its own state, never the raw rung', async ({ page }) => {
    await mockFitness(page, {
      goals: {
        items: [{ goal_id: 9, name: 'Read more', area_id: 1, kind: 'open_ended', status: 'active', pinned: false, rung: 'plain', fraction: null, linked: { habits: [], allowances: [], tasks: [] } }],
        empty: null,
      },
      measures: { items: [], empty: null },
    });
    await page.goto('/areas/1');
    const b = block(page, 'Read more');
    await expect(b.locator('.goal__pill')).toHaveText('Active');
    await expect(b).not.toContainText(/plain|measure|task_share/);
  });
});

test.describe('a level Goal reads its weekly average (LVTM-0041)', () => {
  test('the headline names its week and the week so far sits beneath it', async ({ page }) => {
    await page.goto('/areas/1');
    const b = block(page, 'Body weight');
    await expect(b.getByTestId('goal-current')).toHaveText('184.0 lb');
    await expect(b.getByTestId('goal-current-label')).toContainText('week of Aug 17 avg');
    await expect(b.getByTestId('goal-week-so-far')).toHaveText('· this week so far 182.5 · 2 weigh-ins');
    // A sum Goal has no week to name.
    await expect(block(page, 'Run 600 minutes').getByTestId('goal-current-label')).toHaveCount(0);
  });

  test('daily Readings are faint dots and the weekly averages are the line', async ({ page }) => {
    await page.goto('/areas/1');
    const b = block(page, 'Body weight');
    await expect(b.locator('.measure-chart__dot[data-faint="true"]')).toHaveCount(8);
    await expect(b.locator('.measure-chart__dot[data-avg="true"]')).toHaveCount(5);
    const polyline = await b.locator('.measure-chart__line').getAttribute('points');
    expect(polyline!.trim().split(' ')).toHaveLength(5);
    await expect(b.getByRole('group', { name: 'Chart grain' }).getByRole('button')).toHaveText(['W', 'M']);
    await expect(grain(b, 'W')).toHaveAttribute('aria-pressed', 'true');
    await grain(b, 'M').click();
    await expect(b.locator('.measure-chart__dot[data-avg="true"]')).toHaveCount(2);
    await expect(b.locator('.measure-chart__label')).toContainText('Monthly average');
  });
});

test.describe('the chart draws time and keeps its dots round', () => {
  test('B5: x is spaced by date, so a 13-day gap is a 13-day gap', async ({ page }) => {
    await page.goto('/areas/1');
    const dots = block(page, 'Body weight').locator('.measure-chart__dot:not([data-avg])');
    // Waits for the chart: a bare `count()` read 0 before it drew (chromium, once).
    await expect(dots).toHaveCount(8);
    const left = async (i: number) => parseFloat((await dots.nth(i).getAttribute('style'))!.match(/left:\s*([\d.]+)%/)![1]);
    // The axis runs Jul 30 (mid-week of Jul 27) to Aug 27 (mid-week of Aug 24): 28 days.
    // Aug 2 is day 3, Aug 10 day 11, Aug 23 day 24, Aug 25 day 26.
    expect(await left(0)).toBeCloseTo((3 / 28) * 100, 1);
    expect(await left(4)).toBeCloseTo((11 / 28) * 100, 1);
    expect(await left(5)).toBeCloseTo((24 / 28) * 100, 1);
    expect(await left(7)).toBeCloseTo((26 / 28) * 100, 1);
  });

  test('B5: dots stay circles at Mac width and the label counts readings honestly', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto('/areas/1');
    const b = block(page, 'Body weight');
    const box = (await b.locator('.measure-chart__dot').first().boundingBox())!;
    expect(box.width).toBeCloseTo(box.height, 1);
    // 8 readings fall in 5 ISO weeks (Mondays Jul 27, Aug 3, 10, 17, 24).
    await expect(b.getByRole('img', { name: /^8 readings, 5 points shown/ })).toBeVisible();
    await expect(b.locator('.measure-chart__label')).toContainText('Weekly average');
  });

  test('B5: grain buttons are at least 40x32', async ({ page }) => {
    await page.goto('/areas/1');
    const box = (await grain(block(page, 'Body weight'), 'W').boundingBox())!;
    expect(box.width).toBeGreaterThanOrEqual(40);
    expect(box.height).toBeGreaterThanOrEqual(32);
  });

  test('B5: a day key never collides across years and a sum plots start plus readings', () => {
    const r = (id: number, occurred_on: string, amount: number) => ({ id, occurred_on, amount, note: null });
    const level = buildSeries([r(1, '2025-03-04', 10), r(2, '2026-03-04', 20)], 'level', 0, 'D');
    expect(level.map((p) => p.value)).toEqual([10, 20]);
    const sum = buildSeries([r(1, '2026-03-04', 10), r(2, '2026-03-05', 20)], 'sum', 100, 'D');
    expect(sum.map((p) => p.value)).toEqual([110, 130]);
    const weekly = buildSeries([r(1, '2026-03-02', 10), r(2, '2026-03-04', 30), r(3, '2026-03-16', 50)], 'level', 0, 'W');
    expect(weekly.map((p) => p.value)).toEqual([20, 50]);
  });
});

test.describe('one place for everything (LVTM-0017, LVTM-0019)', () => {
  test('a linked item renders once, inside its Goal; loose ones sit outside', async ({ page }) => {
    await page.goto('/areas/1');
    for (const name of ['Log weight', 'Gym', 'Calories']) {
      await expect(page.locator('[data-row-name]', { hasText: name })).toHaveCount(1);
    }
    await expect(block(page, 'Body weight').locator('[data-row-name]', { hasText: 'Log weight' })).toHaveCount(1);
    await expect(block(page, 'Body weight').locator('[data-row-name]', { hasText: 'Calories' })).toHaveCount(1);
    await expect(block(page, 'Bench 225').locator('[data-row-name]', { hasText: 'Gym' })).toHaveCount(1);
    await expect(page.locator('section:not(.goal) [data-row-name]', { hasText: 'Stretch 10 min' })).toHaveCount(1);
    await expect(page.locator('section:not(.goal) [data-row-name]', { hasText: 'Protein' })).toHaveCount(1);
  });

  test('Discipline and Measured sections are gone', async ({ page }) => {
    await page.goto('/areas/1');
    const headings = await page.$$eval('h2.eyebrow', (ns) => ns.map((n) => n.querySelector('span')?.textContent?.trim()));
    expect(headings).toEqual(['Habits', 'Allowances', 'Last 30 days']);
  });

  test('allowances read in plain words', async ({ page }) => {
    await page.goto('/areas/1');
    const cal = page.locator('.area-row', { hasText: 'Calories' });
    await expect(cal.locator('.area-row__fig')).toContainText('1,650 cal left');
    await expect(cal.locator('.area-row__fig')).toContainText('550 cal of 2,200 cal logged');
    await expect(page.locator('.area-row', { hasText: 'Protein' }).locator('.area-row__fig')).toContainText('60 g to go');
  });

  test('Mac: goals on the left, loose items and history on the right', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto('/areas/1');
    const goal = (await block(page, 'Body weight').boundingBox())!;
    const habits = (await page.locator('section', { has: page.getByRole('heading', { name: 'Habits' }) }).first().boundingBox())!;
    expect(habits.x).toBeGreaterThan(goal.x + goal.width - 1);
    expect(Math.abs(habits.y - goal.y)).toBeLessThan(40);
  });
});

for (const width of [390, 320]) test(`B6: at ${width}px no row name wraps mid-word`, async ({ page }) => {
  await page.setViewportSize({ width, height: 844 });
  await page.goto('/areas/1');
  await expect(page.locator('[data-row-name]').first()).toBeVisible();
  const broken = await page.$$eval('[data-row-name]', (nodes) =>
    nodes.flatMap((node) => {
      const text = node.firstChild;
      if (!text || text.nodeType !== Node.TEXT_NODE) return [];
      const s = text.textContent ?? '';
      return s.split(/\s+/).filter(Boolean).filter((word) => {
        const at = s.indexOf(word);
        const range = document.createRange();
        range.setStart(text, at);
        range.setEnd(text, at + word.length);
        return range.getClientRects().length > 1;
      });
    }),
  );
  expect(broken).toEqual([]);
});

test('B7: a missed period is a stub and a met one a full column, not "0000"', async ({ page }) => {
  await page.goto('/areas/1');
  const strip = page.locator('.area-row', { hasText: 'Stretch 10 min' }).locator('.streak-strip');
  const met = (await strip.locator('i[data-o="met"]').first().boundingBox())!;
  const missed = (await strip.locator('i[data-o="failed"]').first().boundingBox())!;
  expect(met.height).toBeGreaterThanOrEqual(14);
  expect(missed.height).toBeLessThanOrEqual(4);
  await expect(strip).toHaveAttribute('aria-label', /\d+ of the last 10 periods met/);
});
