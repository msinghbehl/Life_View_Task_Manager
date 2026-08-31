import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

for (const theme of ['light', 'dark'] as const) {
  for (const bp of BREAKPOINTS) {
    test(`Sweep preview, ${theme}, ${bp.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: bp.width, height: bp.height });
      await mockApi(page);
      await page.goto('/curate/sweep');
      await setTheme(page, theme);
      await page.reload();
      await page.getByLabel(/re-attribute/i).selectOption({ label: 'Fitness' });
      await expect(page.getByTestId('sweep-total')).toBeVisible();
      await expect(page).toHaveScreenshot(`sweep-preview-${theme}-${bp.name}.png`);
    });
  }
}
