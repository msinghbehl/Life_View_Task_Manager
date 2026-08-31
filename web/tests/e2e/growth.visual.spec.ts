import { test, expect } from '@playwright/test';
import { mockApi, setTheme, BREAKPOINTS } from './fixtures';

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
