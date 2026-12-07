import { test, expect } from '@playwright/test';
import { MONTHLY_TODAY, mockApi, setTheme, BREAKPOINTS } from './fixtures';
import { HISTORY } from './monthlyFixtures';

const WINDOW_LABELS: Record<string, string> = { '30d': '30d', '6mo': '6mo', '1yr': '1yr', all: 'All' };

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    for (const w of Object.keys(WINDOW_LABELS)) {
      test(`Growth, ${w} window, ${theme}, ${bp.name}px`, async ({ page }) => {
        await page.setViewportSize({ width: bp.width, height: bp.height });
        await mockApi(page);
        await page.goto('/growth');
        await setTheme(page, theme);
        await page.reload();
        await page.getByRole('radio', { name: WINDOW_LABELS[w] }).click();
        await expect(page.getByTestId('growth-since')).toBeVisible();
        await expect(page).toHaveScreenshot(`growth-${w}-${theme}-${bp.name}.png`);
      });
    }
  }
}

// ⚠️ Scoped to the section, because the page-level shots above are
// viewport-only and Month by month sits below the fold: they passed
// unchanged the day it was added, having never drawn it.
for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    for (const view of ['Growth', 'Earned & lost', 'Lost'] as const) {
      test(`Growth month by month, ${view}, ${theme}, ${bp.name}px`, async ({ page }) => {
        await page.clock.setFixedTime(new Date(`${MONTHLY_TODAY}T12:00:00`));
        await page.setViewportSize({ width: bp.width, height: bp.height });
        await mockApi(page, { monthly: HISTORY });
        await page.goto('/growth');
        await setTheme(page, theme);
        await page.reload();
        await page.getByRole('radio', { name: view, exact: true }).click();
        await page.locator('.mbm-slot[data-month="2026-02"]').click();
        await page.mouse.move(0, 0); // no hover state baked into the shot
        const section = page.locator('section', { has: page.getByTestId('month-by-month') });
        await expect(section.locator('.mbm-areas__row')).toHaveCount(2);
        await expect(section).toHaveScreenshot(
          `growth-monthly-${view.replace(/\W+/g, '').toLowerCase()}-${theme}-${bp.name}.png`,
        );
      });
    }
  }
}
