import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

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
      await mockApi(page);
      await page.goto('/');
      await setTheme(page, theme);
      await page.reload();
      await page.locator('.gauge-row__add').first().click();
      await expect(page.getByRole('dialog')).toBeVisible();
      await expect(page).toHaveScreenshot(`log-entry-sheet-${theme}-${bp.name}.png`);
    });
  }
}
