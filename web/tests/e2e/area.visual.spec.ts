import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

const EMPTY_ENVELOPE = { items: [], empty: { reason: 'empty-and-correct' as const, message: 'Nothing here yet.' } };

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Area page, populated, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('area-page')).toBeVisible();
      await expect(page).toHaveScreenshot(`area-populated-${theme}-${bp.name}.png`);
    });

    test(`Area page, day-one empty, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page, {
        gauges: EMPTY_ENVELOPE,
        habits30d: EMPTY_ENVELOPE,
        allowances30d: EMPTY_ENVELOPE,
        goalProgress: EMPTY_ENVELOPE,
        measureChart: EMPTY_ENVELOPE,
        heatmap: { items: [], empty: null },
      });
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('area-page')).toBeVisible();
      await expect(page).toHaveScreenshot(`area-empty-${theme}-${bp.name}.png`);
    });
  }
}
