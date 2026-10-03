import { test, expect } from '@playwright/test';
import { mockApi, setTheme } from './fixtures';
import { mockCoverage } from './coverageFixtures';

/** Ticket 110's own visual pass -- 390/1024, both themes (the project's
 * `web/testing.md` rule), independent of `BREAKPOINTS` in `fixtures.ts`
 * since the brief names 390 specifically rather than the shared 320. */
const VIEWPORTS = [
  { name: '390', width: 390, height: 1100 },
  { name: '1024', width: 1024, height: 900 },
];

for (const theme of ['light', 'dark'] as const) {
  for (const vp of VIEWPORTS) {
    test(`Coverage panel, ${theme}, ${vp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await mockApi(page);
      await mockCoverage(page);
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.locator('.coverage-panel')).toBeVisible();
      await expect(page.locator('.coverage-panel')).toHaveScreenshot(
        `coverage-panel-${theme}-${vp.name}.png`,
      );
    });

    test(`Coverage panel, swap offer expanded, ${theme}, ${vp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await mockApi(page);
      await mockCoverage(page);
      await page.goto('/areas/1');
      await setTheme(page, theme);
      await page.reload();
      const calvesRow = page.locator('.coverage-panel__rows > li', { hasText: 'calves' });
      await calvesRow.getByRole('button', { name: 'swap?' }).click();
      await expect(calvesRow.getByText('Standing Calf Raise')).toBeVisible();
      await expect(page.locator('.coverage-panel')).toHaveScreenshot(
        `coverage-panel-swap-${theme}-${vp.name}.png`,
      );
    });
  }
}
