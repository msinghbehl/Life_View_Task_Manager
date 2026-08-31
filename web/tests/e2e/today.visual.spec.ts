import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

/** Visual regression for Today's two data states, at every required
 * breakpoint and theme (ticket 28's own testing decisions). */
for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Today, good day, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.goto('/');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('today-page')).toBeVisible();
      await expect(page.getByTestId('alert-zone')).toHaveCount(0);
      await expect(page).toHaveScreenshot(`today-good-${theme}-${bp.name}.png`);
    });

    test(`Today, alert-zone day, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page, {
        unclassified: [{ id: 1, raw_text: 'lol ok text from telegram', captured_at: '2026-08-30' }],
        overdueGoals: [{ goal_id: 5, name: 'Read 12 books', area_id: 5, days_overdue: 40, slips_exhausted: true }],
      });
      await page.goto('/');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('alert-zone')).toBeVisible();
      await expect(page).toHaveScreenshot(`today-alert-${theme}-${bp.name}.png`);
    });
  }
}
