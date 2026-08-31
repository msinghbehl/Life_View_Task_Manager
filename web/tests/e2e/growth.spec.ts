import { test, expect } from '@playwright/test';
import { mockApi } from './fixtures';

/**
 * Growth's invariants: a `since` date on every window including
 * all-time, no lifetime total anywhere, and the Level rendered as a
 * marker rather than a progress bar (LVTM-0012, ticket 28).
 */

test('section order is fixed: growth, lost/forgone, heatmap, level, coaching', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  const headingTexts = await page.$$eval('h2.eyebrow', (nodes) =>
    nodes.map((n) => n.querySelector('span')?.textContent?.trim()),
  );
  expect(headingTexts).toEqual(['Growth', 'Lost & Forgone', 'Consistency', 'Level', 'Coaching note']);
});

for (const window of ['30d', '6mo', '1yr', 'All']) {
  test(`"${window}" window shows a since date`, async ({ page }) => {
    await mockApi(page);
    await page.goto('/growth');
    await page.getByRole('radio', { name: window }).click();
    await expect(page.getByTestId('growth-since')).toContainText(/since/i);
  });
}

test('no lifetime total is ever rendered -- the Level never shows XP at all', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  const levelSection = page.getByTestId('level-marker');
  await expect(levelSection).toBeVisible();
  await expect(levelSection).not.toContainText('XP');
});

test('Level renders as a marker, never a progress bar', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  await expect(page.locator('progress')).toHaveCount(0);
  await expect(page.getByRole('progressbar')).toHaveCount(0);
  const marker = page.getByTestId('level-marker');
  await expect(marker.locator('.level-marker__glyph')).toBeVisible();
  // No fill-styled bar element (the pattern GaugeRow/AreaShareRow both use).
  await expect(marker.locator('i, .level-marker__bar')).toHaveCount(0);
});

test('Lost and Forgone render as two distinct, non-summed figures', async ({ page }) => {
  await mockApi(page);
  await page.goto('/growth');
  const panel = page.getByTestId('lost-forgone');
  // Two separate cards, never one merged/summed figure.
  await expect(panel.locator('.lost-forgone__card')).toHaveCount(2);
  await expect(panel.locator('.lost-forgone__label')).toHaveText(['Lost', 'Forgone']);
  await expect(panel.locator('.lost-forgone__card--lost .lost-forgone__value')).toContainText('15');
  await expect(panel.locator('.lost-forgone__card--forgone .lost-forgone__value')).toContainText('60');
});

test('a genuinely empty database shows no XP total, not "+1 XP"', async ({ page }) => {
  // ⚠️ Regression test: `core.economy_area.area_share` correctly returns
  // `Fraction(0, 1)` (never a `ZeroDivisionError`) when total Growth
  // across every Area is genuinely zero -- a real, freshly-migrated
  // day-one database. `AreaShareRow` used to report that fraction's
  // denominator straight to the header as if it were the total XP
  // figure, showing "+1 XP" on a database where nothing has ever
  // happened. Only a nonzero numerator can prove the denominator is a
  // meaningful total; a zero-numerator, zero-total row must leave the
  // header at its "—" (no data yet) state instead.
  await mockApi(page, {
    areaShare: {
      applicable: true,
      area_id: 1,
      share: { numerator: 0, denominator: 1 },
      top_rival_area_id: null,
      top_rival_share: { numerator: 0, denominator: 1 },
    },
  });
  await page.goto('/growth');
  const total = page.getByTestId('growth-total-xp');
  await expect(total).toHaveText('— XP');
  await expect(total).not.toContainText('+1');
});
