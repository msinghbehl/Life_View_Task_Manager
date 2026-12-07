import { expect, test } from '@playwright/test';
import { DAY_USD_GAUGE, MONTHLY_TODAY, mockApi } from './fixtures';
import { HISTORY } from './monthlyFixtures';

/**
 * The page must fit a phone (ticket 115).
 *
 * > *"Because we added a plus sign to add in allowances and others in
 * > mobile display, I can't see that sign unless i drag the screen to
 * > little left, so the current view doesn't fit properly."*
 *
 * ⚠️ Every Playwright project was a DESKTOP viewport, on an app that
 * CLAUDE.md calls mobile-first with the iPhone as a primary surface. The
 * suite had therefore never rendered the app at phone width, and a gauge
 * row measuring 419px on a 390px screen shipped with a green run.
 *
 * ⚠️ Asserting that the `+` is merely "visible" is not enough: Playwright
 * counts an off-screen-but-scrollable element as visible, which is
 * exactly how this hid. These measure geometry against the viewport.
 */

/** A `day`-period gauge, because `CommitmentsByPeriod` opens only the
 * `day` group — a `week` fixture renders no `.gauge-row` at all and the
 * test would pass by matching nothing (the trap ticket 90's e2e fell
 * into once). */
const SCENARIO = { gauges: DAY_USD_GAUGE };

test('the page does not scroll horizontally', async ({ page }) => {
  await mockApi(page, SCENARIO);
  await page.goto('/');
  await expect(page.locator('.gauge-row').first()).toBeVisible();

  const overflow = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    clientWidth: document.documentElement.clientWidth,
    past: Array.from(document.querySelectorAll<HTMLElement>('body *'))
      .filter((el) => el.getBoundingClientRect().right > document.documentElement.clientWidth + 1)
      .slice(0, 5)
      .map((el) => `${el.className || el.tagName}@${Math.round(el.getBoundingClientRect().right)}px`),
  }));

  expect(
    overflow.scrollWidth,
    `page is ${overflow.scrollWidth - overflow.clientWidth}px too wide; past the right edge: ${overflow.past.join(', ')}`,
  ).toBeLessThanOrEqual(overflow.clientWidth);
});

test('the + control is inside the viewport, not merely rendered', async ({ page }) => {
  await mockApi(page, SCENARIO);
  await page.goto('/');
  const add = page.locator('.gauge-row__add').first();
  await expect(add).toBeVisible();

  const { right, viewport } = await add.evaluate((el) => ({
    right: el.getBoundingClientRect().right,
    viewport: document.documentElement.clientWidth,
  }));
  expect(right, `+ ends at ${right}px on a ${viewport}px screen`).toBeLessThanOrEqual(viewport);
});

test('a habit row fits too — it carries the same freeze control', async ({ page }) => {
  await mockApi(page, SCENARIO);
  await page.goto('/');
  const row = page.locator('.rows > li').filter({ has: page.locator('.row-name') }).first();
  await expect(row).toBeVisible();

  const past = await row.evaluate((el) => {
    const vw = document.documentElement.clientWidth;
    return Array.from(el.querySelectorAll<HTMLElement>('*'))
      .map((c) => ({ cls: String(c.className || c.tagName), right: Math.round(c.getBoundingClientRect().right) }))
      .filter((c) => c.right > vw + 1);
  });
  expect(past, `past the right edge: ${JSON.stringify(past)}`).toEqual([]);
});

test('Growth\'s month-by-month chart fits the phone: the strip scrolls, the page does not', async ({ page }) => {
  await page.clock.setFixedTime(new Date(`${MONTHLY_TODAY}T12:00:00`));
  await mockApi(page, { monthly: HISTORY });
  await page.goto('/growth');
  await expect(page.locator('.mbm-areas__row').first()).toBeVisible();

  const width = await page.evaluate(() => document.documentElement.clientWidth);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  const rights = await page
    .locator('.mbm-switch, .mbm-years, .mbm-chart, .mbm-figs, .mbm-areas li, .mbm-areas li > span')
    .evaluateAll((els) => els.map((el) => el.getBoundingClientRect().right));
  expect(rights.length).toBeGreaterThan(10);
  for (const right of rights) expect(right).toBeLessThanOrEqual(width + 1);
});
