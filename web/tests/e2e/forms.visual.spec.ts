import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS, DAY_USD_GAUGE } from './fixtures';

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Create form (habit), ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.goto('/create?from=42&kind=habit');
      await setTheme(page, theme);
      await page.reload();
      await expect(page.getByTestId('create-entity-form')).toBeVisible();
      await expect(page).toHaveScreenshot(`create-form-habit-${theme}-${bp.name}.png`);
    });

    test(`LogEntry sheet, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      // ⚠️ `DEFAULT_GAUGE_ITEM` is `period: 'week'`, and ticket 57's
      // `CommitmentsByPeriod` opens only the `day` group — so the `+`
      // button sat inside a collapsed section and these eight tests
      // TIMED OUT rather than failing with a message that named the
      // cause. See `fixtures.ts::DAY_USD_GAUGE`.
      await mockApi(page, { gauges: DAY_USD_GAUGE });
      await page.goto('/');
      await setTheme(page, theme);
      await page.reload();
      await page.locator('.gauge-row__add').first().click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await expect(page).toHaveScreenshot(`log-entry-sheet-${theme}-${bp.name}.png`);
    });
  }
}
